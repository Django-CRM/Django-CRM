import { fail } from '@sveltejs/kit';
import * as env from '$app/env/public';
import {
  getMailboxes,
  createMailbox,
  updateMailbox,
  deleteMailbox,
  topicArnEdit,
  webhookSecretEdit
} from '#lib/server/v2/inbound-email.js';
import { getOrgPeopleAndTeams } from '#lib/server/v2/org-people.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiStatus } from '#lib/api-errors.js';
import { getLeadSources } from '#lib/server/v2/lead-sources.js';
import type { Actions, PageServerLoad } from './$types';

// The mailbox list and the create/edit form's assignee picker are two
// independent fetches: `getMailboxes` does not fold `getOrgPeopleAndTeams`
// into its own return, because `getSettingsHub` (the settings-hub aggregator)
// also calls `getMailboxes` and only ever reads `.totals` off it. Folding the
// picker fetch in there would fire an extra, unused
// `/users/get-teams-and-users/` request on every settings-hub load. Fetched
// in parallel here instead, since this is the one place both are actually
// needed. This resource has no team FK, so only `.people` is read below, but
// `getOrgPeopleAndTeams` returns both and spreading both is harmless.
export const load: PageServerLoad = async ({ cookies }) => {
  const [data, options, { sources }] = await Promise.all([
    getMailboxes({ cookies }),
    getOrgPeopleAndTeams(cookies),
    getLeadSources({ cookies })
  ]);
  return { ...data, ...options, sources, api_base: env.PUBLIC_DJANGO_API_URL ?? '' };
};

/**
 * Everything both the create and edit form submit. `webhook_secret` is read
 * only when typed (`webhookSecretEdit`); the form is never prefilled with it.
 * `is_active` is likewise deliberately not
 * read here: only the create form carries that checkbox (the edit form's own
 * row control, Turn off / Turn on, owns that state), so reading
 * `form.get('is_active')` here would answer `false` on every edit submit,
 * since an absent checkbox and an unchecked one look identical to `FormData`.
 * The `create` action below attaches `is_active` itself, straight from the
 * one form that renders it.
 *
 * `topic_arn` is read only when the admin changed it from the value the form
 * was prefilled with (`topic_arn_was`); see `topicArnEdit`.
 */
function readValues(form: FormData) {
  const values: Record<string, unknown> = {
    // Absent when the server generates the address, or for a generated one,
    // whose address and provider are the server's.
    address: form.has('address') ? (form.get('address')?.toString().trim() ?? '') : undefined,
    provider: form.has('provider') ? (form.get('provider')?.toString() ?? '') : undefined,
    default_priority: form.get('default_priority')?.toString() ?? '',
    default_case_type: form.get('default_case_type')?.toString() ?? '',
    default_assignee_id: form.get('default_assignee_id')?.toString() ?? '',
    topic_arn: topicArnEdit(form.get('topic_arn'), form.get('topic_arn_was')),
    webhook_secret: webhookSecretEdit(form.get('webhook_secret'))
  };
  // The lead fields travel only when the form drew them: an API that cannot
  // make lead addresses gets the body it always got.
  for (const key of ['creates', 'lead_source', 'lead_source_detail']) {
    const value = form.get(key);
    if (value !== null) values[key] = value.toString();
  }
  // A hidden `false` sits before the checkbox, so an unticked box still sends.
  if (form.has('send_acknowledgment')) {
    values.send_acknowledgment = form.getAll('send_acknowledgment').includes('true');
  }
  return values;
}

export const actions: Actions = {
  // Admin-only server-side (`InboundMailboxListCreateView.post` calls
  // `_is_admin` first). `can_edit` only hides the control.
  async create(event) {
    const form = await event.request.formData();
    const values = {
      ...readValues(form),
      is_active: form.get('is_active') === 'true',
      // "Generate an address" is offered only while the server has a domain.
      generate_address: form.get('address_mode') === 'generate'
    };
    try {
      await createMailbox(event, values);
    } catch (err) {
      if (apiStatus(err) === 403) {
        return fail(403, { create: { error: 'Only an admin can change inbound mailboxes.' } });
      }
      return fail(400, { create: { error: readableError(err, 'Could not add the address.') } });
    }
    return { created: true };
  },

  async update(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    const values = readValues(form);
    try {
      await updateMailbox(event, id, values);
    } catch (err) {
      if (apiStatus(err) === 403) {
        return fail(403, { update: { error: 'Only an admin can change inbound mailboxes.' } });
      }
      return fail(400, { update: { error: readableError(err, 'Could not save the address.') } });
    }
    return { updated: true };
  },

  async deactivate(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    try {
      await updateMailbox(event, id, { is_active: false });
    } catch (err) {
      if (apiStatus(err) === 403) {
        return fail(403, { deactivate: { error: 'Only an admin can change inbound mailboxes.' } });
      }
      return fail(400, {
        deactivate: { error: readableError(err, 'Could not turn the address off.') }
      });
    }
    return { deactivated: true };
  },

  // A row's own action, not a reuse of `update`. `readValues` builds a full
  // mailbox payload from the form, and this control only ever submits an id:
  // if it posted through `update`, `address` would read back as `''`
  // (`FormData` has no key for it) and `createMailbox`/`updateMailbox`'s own
  // `buildBody` would forward that, and `validate_address` would reject the
  // empty string on its way to blanking the address. Calling `updateMailbox`
  // directly with only `{ is_active: true }` sidesteps `readValues` entirely,
  // so the PUT body is `{ is_active: true }` and nothing else.
  async activate(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    try {
      await updateMailbox(event, id, { is_active: true });
    } catch (err) {
      if (apiStatus(err) === 403) {
        return fail(403, { activate: { error: 'Only an admin can change inbound mailboxes.' } });
      }
      return fail(400, {
        activate: { error: readableError(err, 'Could not turn the address on.') }
      });
    }
    return { activated: true };
  },

  // `InboundMailboxDetailView.delete` is a hard delete. The topic pin and the
  // webhook lookup go with the row, so a delivery already in flight from AWS
  // is refused, not just left unopened. The row control that posts here says
  // so before it does.
  async remove(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    try {
      await deleteMailbox(event, id);
    } catch (err) {
      if (apiStatus(err) === 403) {
        return fail(403, { remove: { error: 'Only an admin can change inbound mailboxes.' } });
      }
      return fail(400, { remove: { error: readableError(err, 'Could not delete the address.') } });
    }
    return { removed: true };
  }
};

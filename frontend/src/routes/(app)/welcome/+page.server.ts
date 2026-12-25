import { fail } from '@sveltejs/kit';
import { apiRequest, type FormBody } from '#lib/api-helpers.js';
import type { components } from '#lib/api-schema.js';
import { createContact } from '#lib/server/v2/contacts.js';
import { createLead, myProfileId } from '#lib/server/v2/leads.js';
import { saveRefusal } from '#lib/server/v2/record-custom-fields.js';
import {
  PERSON_FIELDS,
  isPersonKind,
  personName,
  personProblem,
  type PersonValues
} from '#lib/v2/first-person.js';
import type { Actions } from './$types';

type Schemas = components['schemas'];

export const actions = {
  add: async ({ cookies, request }) => {
    const form = await request.formData();
    const text = (key: string) => form.get(key)?.toString().trim() ?? '';
    const kind = form.get('kind');
    const values = Object.fromEntries(PERSON_FIELDS.map((f) => [f, text(f)])) as PersonValues;

    if (!isPersonKind(kind)) return fail(400, { error: 'Choose who this person is.', values });
    const problem = personProblem(kind, values);
    if (problem) return fail(400, { error: problem, values, kind });

    const create = kind === 'leads' ? createLead : createContact;
    try {
      const body = { ...values, assigned_to: await myProfileId(cookies) };
      const { id } = await create({ cookies }, body);
      return { person: { kind, id, name: personName(values) } };
    } catch (err) {
      return fail(400, {
        error: saveRefusal(err, [], 'Could not save this person.').error,
        values,
        kind
      });
    }
  },

  followUp: async ({ cookies, request }) => {
    const form = await request.formData();
    const text = (key: string) => form.get(key)?.toString() ?? '';
    const kind = form.get('kind');
    if (!isPersonKind(kind)) return fail(400, { error: 'Choose who this person is.' });
    const person = { kind, id: text('id'), name: text('name') };
    const due = text('due_date');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(due)) {
      return fail(400, { error: 'Choose when to follow up.', person });
    }

    try {
      const me = await myProfileId(cookies);
      const body: FormBody<Schemas['TaskCreateSwaggerRequest']> = {
        title: `Follow up with ${person.name}`.slice(0, 200),
        status: 'New',
        priority: 'Medium',
        due_date: due,
        assigned_to: me ? [me] : [],
        ...(kind === 'leads' ? { lead: person.id } : { contacts: [person.id] })
      };
      await apiRequest('/tasks/', { method: 'POST', body }, { cookies });
    } catch (err) {
      return fail(400, {
        error: saveRefusal(err, [], 'Could not save the follow-up.').error,
        person
      });
    }
    return { person, due };
  }
} satisfies Actions;

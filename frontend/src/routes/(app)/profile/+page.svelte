<script lang="ts">
  import { resolve } from '$app/paths';
  /**
   * Your own account.
   *
   * The fields that are NOT editable here are the interesting ones. Role is
   * shown and cannot be changed from this page. The API refuses to let anyone
   * change their own role (ProfileSelfUpdateSerializer names only name and
   * phone), and an input that always fails is worse than no input. Same for the
   * organization: which org you are in decides which rows you can see at all,
   * and it comes from the JWT, not from a form.
   *
   * Two things you CAN do: edit your name and phone (PATCH /profile/), and
   * switch org, a real action that re-issues the token rather than editing a
   * field, so it goes through its own action and the copy says so.
   */
  import type { SubmitFunction } from '$app/forms';
  import { enhance } from '#lib/enhance.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import { relativeDays, shortDate, count } from '#lib/v2/format.js';
  import { ROLE_LABEL, ROLE_TONE } from '#lib/v2/enums.js';
  import {
    KeyRound,
    Lock,
    ArrowLeftRight,
    CalendarClock,
    CalendarDays,
    MailCheck,
    Trash2
  } from '@lucide/svelte';
  import { isOn, labelOf } from '#lib/v2/modules.js';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { DOCS_NOTIFICATIONS } from '#lib/v2/lead-alerts.js';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let p = $derived(data.profile);

  // Only the modules that are on: each row opens its module's page.
  let showsLeads = $derived(isOn(data.modules, 'leads'));
  let showsMorning = $derived(
    p.daily_email !== null && (showsLeads || isOn(data.modules, 'tasks'))
  );
  // Each kind of alert that can also reach the phone, while its module is on.
  let phoneAlerts = $derived(
    (
      [
        ['leads', 'lead_alerts_push', 'Leads', 'Assigned to you, new, enquired again or waiting'],
        ['tasks', 'task_alerts_push', 'Tasks', 'Assigned to you'],
        ['tickets', 'ticket_alerts_push', 'Tickets', 'Assigned to you, or you are mentioned'],
        ['invoices', 'estimate_alerts_push', 'Estimates', 'Approvals, and the client’s answer']
      ] as const
    ).filter(([module]) => isOn(data.modules, module))
  );
  let workRows = $derived(
    [
      { key: 'goals', path: '/goals', body: 'Your quota and how it is pacing' },
      { key: 'timesheet', path: '/timesheet', body: 'Hours you have logged this week' },
      { key: 'tasks', path: '/tasks', body: 'What is assigned to you' }
    ].filter((row) => isOn(data.modules, row.key))
  );
  let name = $derived(`${p.user_details.first_name} ${p.user_details.last_name}`.trim());

  // Editing name + phone. The backend stores one `name` on User, so the form
  // offers a single full-name field rather than the split the header renders.
  let editing = $state(false);
  let editName = $state('');
  let editPhone = $state('');

  function openEdit() {
    editName = name;
    editPhone = p.phone || '';
    editing = true;
  }

  const onEdit: SubmitFunction = ({ formData }) => {
    // Only send the field the person actually changed. The PATCH treats an
    // absent field as "leave it alone", so an untouched phone is not
    // re-validated, which matters because some seeded numbers carry an
    // extension the validator rejects, and re-sending one would block a plain
    // name change. Same rule the leads form uses for its owner select.
    if ((formData.get('name') ?? '') === name) formData.delete('name');
    if ((formData.get('phone') ?? '') === (p.phone || '')) formData.delete('phone');

    return async ({ result, update }) => {
      if (result.type === 'success') {
        editing = false;
        await update(); // reloads the profile with the saved values
      } else {
        await update({ reset: false }); // keep what they typed, show the message
      }
    };
  };

  // `form` is shared by both actions; the switch action tags its failures.
  let editError = $derived(
    form?.scope === 'switch' || form?.scope === 'alerts' ? '' : (form?.message ?? '')
  );
  let alertsError = $derived(form?.scope === 'alerts' ? (form?.message ?? '') : '');
  let alertsSaved = $derived(form?.scope === 'alerts' && form?.saved === true);
  let switchError = $derived(form?.scope === 'switch' ? (form?.message ?? '') : '');
</script>

<PageHeader title={name} record>
  {#snippet sub()}
    {ROLE_LABEL[p.role]} · {data.org.name} · joined {shortDate(p.joined_at)}
  {/snippet}
  {#snippet actions()}
    {#if !editing}
      <button class="v2-btn v2-btn-primary" onclick={openEdit}>Edit details</button>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:18px;padding-bottom:32px">
    <div class="v2-split">
      <div>
        <div class="v2-label" style="margin-bottom:10px">You</div>

        {#if editing}
          <form
            class="v2-card"
            method="POST"
            action="?/edit"
            use:enhance={onEdit}
            style="padding:17px 18px;margin-bottom:20px"
          >
            <div class="v2-field">
              <label for="f-name">Full name</label>
              <input
                id="f-name"
                name="name"
                class="v2-input"
                bind:value={editName}
                maxlength="255"
              />
            </div>
            <div class="v2-field" style="margin-top:12px">
              <label for="f-phone">Phone</label>
              <input
                id="f-phone"
                name="phone"
                class="v2-input"
                bind:value={editPhone}
                placeholder="+44 20 7946 0100"
              />
              <p class="v2-hint">Digits and separators only. Leave blank to remove it.</p>
            </div>
            {#if editError}
              <p class="v2-error" style="margin-top:10px">{editError}</p>
            {/if}
            <div style="display:flex;gap:8px;margin-top:16px">
              <button class="v2-btn v2-btn-primary" type="submit">Save</button>
              <button class="v2-btn" type="button" onclick={() => (editing = false)}>Cancel</button>
            </div>
          </form>
        {:else}
          <div class="v2-card" style="padding:17px 18px;margin-bottom:20px">
            <div style="display:flex;gap:13px;align-items:center;margin-bottom:16px">
              <Avatar {name} size={46} />
              <div style="min-width:0">
                <div style="font-weight:640;font-size:15px">{name}</div>
                <div class="v2-sub" style="font-size:var(--v2-text-sm)">{p.user_details.email}</div>
              </div>
            </div>
            <dl class="v2-kv">
              <dt>Phone</dt>
              <dd class="v2-num" style="font-size:var(--v2-text-sm)">{p.phone || '—'}</dd>
              <dt>Teams</dt>
              <dd>{p.teams.join(', ') || '—'}</dd>
              <dt>Joined</dt>
              <dd>{shortDate(p.joined_at)}</dd>
              <dt>Last signed in</dt>
              <dd>{relativeDays(p.last_login)}</dd>
            </dl>
          </div>
        {/if}

        <div class="v2-label" style="margin-bottom:10px">Organizations</div>
        <div class="v2-card" style="overflow:hidden">
          {#each p.orgs as o (o.id)}
            <div class="v2-setting">
              <div class="v2-setting-body">
                <b>{o.name}</b>
                <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                  You are {o.role === 'ADMIN' ? 'an' : 'a'}
                  {ROLE_LABEL[o.role].toLowerCase()} here
                </span>
              </div>
              {#if o.is_current}
                <Pill tone="ink" dot>Current</Pill>
              {:else}
                <!-- Switching org re-issues the token; it does not edit a field
                     on this page. The action swaps the cookies and reloads. -->
                <form method="POST" action="?/switchOrg" use:enhance class="v2-inline-form">
                  <input type="hidden" name="org_id" value={o.id} />
                  <button class="v2-btn v2-btn-sm" type="submit">
                    <ArrowLeftRight size={12} />Switch
                  </button>
                </form>
              {/if}
            </div>
          {/each}
        </div>
        {#if switchError}
          <p class="v2-error" style="margin-top:9px">{switchError}</p>
        {/if}
        <p class="v2-sub" style="font-size:var(--v2-text-xs);margin-top:11px">
          Switching organization signs you in again with a new token. Which org you are in decides
          which records exist for you at all, so it is not a filter you can toggle.
        </p>
      </div>

      <div>
        <div class="v2-label" style="margin-bottom:10px">Access</div>
        <div class="v2-card" style="overflow:hidden;margin-bottom:20px">
          <div class="v2-setting">
            <div class="v2-setting-body">
              <b>Role</b>
              <!-- Displayed, never editable from here. -->
              <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                Set by an admin. You cannot change your own role.
              </span>
            </div>
            <Lock size={14} style="color:var(--v2-slate);flex:none" />
            <Pill tone={ROLE_TONE[p.role]}>{ROLE_LABEL[p.role]}</Pill>
          </div>
          <!-- /profile/tokens, not /settings/api-tokens. The settings page is
               the org-wide oversight list and 403s a member, so this count used
               to lead most of the people who clicked it to "Admins only". -->
          <a class="v2-setting" href={resolve('profile/tokens')}>
            <div class="v2-setting-body">
              <b>API tokens</b>
              <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                Each one signs in as you, with your role.
              </span>
            </div>
            <KeyRound size={14} style="color:var(--v2-slate);flex:none" />
            <span class="v2-num" style="font-size:var(--v2-text-md);font-weight:600">
              {count(p.active_token_count)}
            </span>
          </a>
          <!-- Hosted only, like custom objects, whose answer says which this is. -->
          {#if data.customObjects !== null}
            <a class="v2-setting" href={resolve('profile/booking')}>
              <div class="v2-setting-body">
                <b>Booking link</b>
                <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                  People pick a free time with you, and land in your CRM.
                </span>
              </div>
              <CalendarClock size={14} style="color:var(--v2-slate);flex:none" />
            </a>
          {/if}
          {#if isOn(data.modules, 'tasks')}
            <a class="v2-setting" href={resolve('profile/calendar-feed')}>
              <div class="v2-setting-body">
                <b>Calendar feed</b>
                <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                  Your open tasks in Google Calendar, Outlook or Apple Calendar.
                </span>
              </div>
              <CalendarDays size={14} style="color:var(--v2-slate);flex:none" />
            </a>
          {/if}
          <a class="v2-setting" href={resolve('profile/email-log')}>
            <div class="v2-setting-body">
              <b>Email log</b>
              <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                A private address that logs the emails you send.
              </span>
            </div>
            <MailCheck size={14} style="color:var(--v2-slate);flex:none" />
          </a>
          <div class="v2-setting">
            <div class="v2-setting-body">
              <b>Sign-in method</b>
              <!-- It used to say "Google, on <email>", which is false for
                   anyone who signed in with an emailed code. Nothing in the
                   payload says which was used, so this states what holds for
                   both rather than guessing. -->
              <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                {p.user_details.email}, by Google or an emailed code. There is no password to
                change.
              </span>
            </div>
          </div>
          <a class="v2-setting" href={resolve('account/delete')}>
            <div class="v2-setting-body">
              <b>Delete account</b>
              <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                Deactivated for 30 days, then deleted for good.
              </span>
            </div>
            <Trash2 size={14} style="color:var(--v2-slate);flex:none" />
          </a>
        </div>

        {#if showsMorning || phoneAlerts.length}
          <div class="v2-label" style="margin-bottom:10px">Alerts</div>
          <form
            class="v2-card"
            method="POST"
            action="?/alerts"
            use:enhance={() =>
              async ({ update }) =>
                update({ reset: false })}
            style="overflow:hidden;margin-bottom:20px"
          >
            {#if showsMorning}
              <input type="hidden" name="shown" value="daily_email" />
              <label class="v2-setting">
                <div class="v2-setting-body">
                  <b>Morning email</b>
                  <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                    What you have to do today. Only sent when there is something.
                  </span>
                </div>
                <input type="checkbox" name="daily_email" checked={p.daily_email} />
              </label>
            {/if}
            {#if showsLeads}
              <input type="hidden" name="shown" value="lead_alerts_email" />
              <label class="v2-setting">
                <div class="v2-setting-body">
                  <b>Lead alerts by email</b>
                  <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                    An email when a lead is assigned to you or enquires again.
                  </span>
                </div>
                <input type="checkbox" name="lead_alerts_email" checked={p.lead_alerts_email} />
              </label>
            {/if}
            {#if phoneAlerts.length}
              <p class="v2-sub phone-note">
                <b>On your phone.</b> A push to the BottleCRM app. In-app notifications are always
                kept.
                <a href={DOCS_NOTIFICATIONS} target="_blank" rel="noopener noreferrer">Read more</a>
              </p>
            {/if}
            {#each phoneAlerts as [, name, label, what] (name)}
              <input type="hidden" name="shown" value={name} />
              <label class="v2-setting">
                <div class="v2-setting-body">
                  <b>{label}</b>
                  <span class="v2-sub" style="font-size:var(--v2-text-xs)">{what}.</span>
                </div>
                <input type="checkbox" {name} aria-label="{label} on the phone" checked={p[name]} />
              </label>
            {/each}
            <div style="padding:12px 16px;display:flex;gap:10px;align-items:center">
              <button class="v2-btn v2-btn-primary" type="submit">Save alerts</button>
              {#if alertsSaved}<span class="v2-sub" style="font-size:var(--v2-text-sm)">
                  Saved.
                </span>{/if}
              {#if alertsError}<span class="v2-error">{alertsError}</span>{/if}
            </div>
          </form>
        {/if}

        {#if workRows.length}
          <div class="v2-label" style="margin-bottom:10px">Where your work shows up</div>
          <div class="v2-card" style="overflow:hidden">
            {#each workRows as row (row.key)}
              <a class="v2-setting" href={resolve(asInternalPath(row.path))}>
                <div class="v2-setting-body">
                  <b>{labelOf(data.modules, row.key)}</b>
                  <span class="v2-sub" style="font-size:var(--v2-text-xs)">{row.body}</span>
                </div>
              </a>
            {/each}
          </div>
        {/if}
      </div>
    </div>
  </div>
</div>

<style>
  /* The Switch button sits in a form so it can POST; keep it laid out exactly
     as the bare button was (the row uses flex; the form must not add a box). */
  .v2-inline-form {
    display: contents;
  }
  .phone-note {
    margin: 0;
    padding: 14px 14px 4px;
    font-size: var(--v2-text-xs);
  }
</style>

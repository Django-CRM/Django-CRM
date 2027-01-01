<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  /**
   * Who can get in, and how much they can do.
   *
   * ROLE IS DISPLAYED HERE, DECIDED ON THE SERVER.
   * `role` comes from the Profile the API returned. This page renders it and
   * offers to change it; the server decides whether the change is allowed. Two
   * rules the endpoint enforces and this page mirrors as hints only, nobody
   * changes their own role, and the org keeps at least one admin. Mirroring
   * them is a courtesy so a button does not 400; it is not the control. The
   * real enforcement is in common/views/user_views.py, because anyone can skip
   * this page entirely with curl, which is exactly how a member used to PATCH
   * themselves to admin before that path was closed.
   *
   * The row that matters most is the quiet one: a deactivated account with a
   * not-yet-revoked API token. Deactivating a login already stops that token at
   * the door; resolve_valid_pat rejects a token whose profile.is_active is
   * false, but it is dormant, not revoked, and would authenticate again the
   * moment the account is reactivated. That is why the count is here: an
   * offboarding to-do, not a live breach.
   */
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import { count, plural, relativeDays } from '#lib/v2/format.js';
  import { ROLE_LABEL, ROLE_TONE } from '#lib/v2/enums.js';
  import type { SubmitFunction } from '$app/forms';
  import { enhance } from '#lib/enhance.js';
  import { KeyRound, LayoutGrid, Table2, UserPlus } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let inviting = $state(false);
  let busy = $state(false);
  /** The team whose form is open: its id, `'new'`, or none. */
  let editingTeam = $state<string | null>(null);

  const people = $derived(data.forbidden ? [] : [...data.active, ...data.inactive]);
  type Person = (typeof people)[number];
  const lastAdmin = $derived(data.forbidden ? null : data.last_admin_id);

  const teamSubmit: SubmitFunction = () => {
    busy = true;
    return async ({ update, result }) => {
      await update({ reset: false });
      busy = false;
      if (result.type === 'success') editingTeam = null;
    };
  };

  /** A submit handler that flips `busy` while the action runs. */
  const working: SubmitFunction = () => {
    busy = true;
    return async ({ update }) => {
      await update();
      busy = false;
    };
  };

  /** The invite form both submits and, on success, closes itself. */
  const inviteSubmit: SubmitFunction = () => {
    busy = true;
    return async ({ update, result }) => {
      await update();
      busy = false;
      if (result?.type === 'success' && result?.data?.invited) inviting = false;
    };
  };
</script>

{#snippet teamForm(id: string | null, name: string, memberIds: string[])}
  <form method="POST" action="?/saveTeam" use:enhance={teamSubmit} class="team-form">
    {#if id}<input type="hidden" name="id" value={id} />{/if}
    <label class="v2-label" for="team-name">Team name</label>
    <input
      id="team-name"
      name="name"
      class="v2-input"
      required
      maxlength="100"
      value={name}
      style="max-width:320px"
    />
    <fieldset>
      <legend class="v2-label">Members</legend>
      <!-- Somebody deactivated is offered only while they are in the team, so
           saving does not drop them: their manager still covers their work. -->
      {#each people.filter((p) => p.is_active || memberIds.includes(p.id)) as p (p.id)}
        <label class="team-person">
          <input type="checkbox" name="users" value={p.id} checked={memberIds.includes(p.id)} />
          <span>
            {p.name}{#if p.role !== 'USER'}, {ROLE_LABEL[
                p.role
              ].toLowerCase()}{/if}{#if !p.is_active}, deactivated{/if}
          </span>
        </label>
      {/each}
    </fieldset>
    {#if form?.team?.error}
      <p class="v2-sub" role="alert" style="color:var(--v2-rust);font-size:var(--v2-text-sm)">
        {form.team.error}
      </p>
    {/if}
    <div style="display:flex;gap:8px">
      <button class="v2-btn v2-btn-primary" disabled={busy}>Save team</button>
      <button type="button" class="v2-btn" disabled={busy} onclick={() => (editingTeam = null)}>
        Cancel
      </button>
    </div>
  </form>
{/snippet}

{#snippet roles(m: Person)}
  <!-- One button per role they do not hold. The last admin
                           cannot be demoted; the server enforces it too. -->
  <form method="POST" action="?/setRole" use:enhance={working}>
    <input type="hidden" name="userId" value={m.user_id} />
    <span class={data.view === 'table' ? 'inline' : undefined}>
      {#each (data.roles ?? []).filter((r) => r !== m.role) as role (role)}
        <button
          class={data.view === 'table' ? 'v2-btn v2-btn-sm' : undefined}
          name="role"
          value={role}
          disabled={busy || (m.role === 'ADMIN' && m.user_id === lastAdmin)}
          title={m.role === 'ADMIN' && m.user_id === lastAdmin
            ? 'The org must keep at least one admin'
            : ''}
        >
          Make {ROLE_LABEL[role].toLowerCase()}
        </button>
      {/each}
    </span>
  </form>
{/snippet}

{#snippet access(m: Person)}
  <!-- Activate / deactivate. The last active admin cannot
                           be deactivated; the server refuses it with a 400. -->
  <form method="POST" action="?/setStatus" use:enhance={working}>
    <input type="hidden" name="userId" value={m.user_id} />
    <input type="hidden" name="status" value={m.is_active ? 'Inactive' : 'Active'} />
    <button
      class={data.view === 'table' ? 'v2-btn v2-btn-sm' : undefined}
      disabled={busy || (m.is_active && m.user_id === lastAdmin)}
      title={m.is_active && m.user_id === lastAdmin
        ? 'The org must keep at least one active admin'
        : ''}
      style={m.is_active ? 'color:var(--v2-rust)' : ''}
    >
      {m.is_active ? 'Deactivate' : 'Reactivate'}
    </button>
  </form>
{/snippet}

{#if data.forbidden}
  <PageHeader title="Team and access" />
  <div class="v2-pad" style="padding-top:40px">
    <NextAction
      label="Admins only"
      text="Managing people, roles and access is limited to organization admins. Ask an admin on your team if you need someone added or a role changed."
    />
  </div>
{:else}
  <PageHeader title="Team and access">
    {#snippet sub()}
      <span class="v2-num">{count(data.totals.count)}</span>
      {plural(data.totals.count, 'person', 'people')} ·
      <span class="v2-num">{count(data.totals.admins)}</span>
      {data.totals.admins === 1 ? 'admin' : 'admins'}
      {#if data.view === 'cards'}
        · <span class="v2-num">{count(data.totals.never_signed_in)}</span> never signed in
        {#if data.totals.deactivated}
          · <span class="v2-num">{count(data.totals.deactivated)}</span> deactivated
        {/if}
      {/if}
    {/snippet}
    {#snippet actions()}
      <button class="v2-btn v2-btn-primary" onclick={() => (inviting = !inviting)}>
        <UserPlus />Invite
      </button>
    {/snippet}
  </PageHeader>

  {#if data.view === 'table'}
    <div class="v2-pad" style="padding-top:16px;flex:none">
      <div class="v2-stats">
        <StatCard label="Active people" value={count(data.totals.count)} tone="ink" />
        <StatCard
          label="Admins"
          value={count(data.totals.admins)}
          tone="clay"
          detail="Can change roles and org settings"
        />
        <StatCard
          label="Never signed in"
          value={count(data.totals.never_signed_in)}
          tone={data.totals.never_signed_in ? 'clay' : 'slate'}
          detail={data.totals.never_signed_in
            ? 'Invited, seat unclaimed'
            : 'Everyone has signed in'}
        />
        <StatCard label="Deactivated" value={count(data.totals.deactivated)} tone="slate" />
      </div>
    </div>
  {/if}

  <div class="v2-scroll">
    <div class="v2-pad" style="padding-top:12px;padding-bottom:32px">
      {#if inviting}
        <form
          method="POST"
          action="?/invite"
          use:enhance={inviteSubmit}
          class="v2-card"
          style="padding:14px 15px;margin-bottom:18px;display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap"
        >
          <div style="flex:1;min-width:220px">
            <label class="v2-label" for="invite-email" style="display:block;margin-bottom:4px">
              Invite by email
            </label>
            <input
              id="invite-email"
              name="email"
              type="email"
              required
              class="v2-input"
              style="width:100%"
              placeholder="name@company.com"
            />
          </div>
          <div>
            <label class="v2-label" for="invite-role" style="display:block;margin-bottom:4px">
              Role
            </label>
            <select id="invite-role" name="role" class="v2-input" style="width:130px">
              {#each data.roles as role (role)}
                <option value={role}>{ROLE_LABEL[role]}</option>
              {/each}
            </select>
          </div>
          <button class="v2-btn v2-btn-primary" disabled={busy}>Send invite</button>
          <button type="button" class="v2-btn" disabled={busy} onclick={() => (inviting = false)}>
            Cancel
          </button>
          {#if form?.invite?.error}
            <p
              class="v2-sub"
              style="color:var(--v2-rust);font-size:var(--v2-text-sm);flex-basis:100%;margin:2px 0 0"
            >
              {form.invite.error}
            </p>
          {/if}
        </form>
      {/if}

      {#if form?.invited}
        <p
          class="v2-sub"
          style="color:var(--v2-moss);font-size:var(--v2-text-sm);margin:0 0 16px;font-weight:550"
        >
          {form.invited} is a member now, and we emailed them a sign-in link. They show below as “never”
          signed in until they use it.
        </p>
      {:else if form?.error}
        <div style="margin-bottom:16px">
          <NextAction label="That did not work" text={form.error} tone="rust" />
        </div>
      {/if}

      {#if data.totals.tokens_on_deactivated}
        <!--
          A dormant liability, not a live one. Deactivating a profile already
          stops its tokens at login (resolve_valid_pat checks profile.is_active),
          but it does not revoke the PersonalAccessToken rows. They would
          authenticate again if the account were reactivated. Worth clearing as
          part of offboarding, hence clay rather than rust.
        -->
        <div style="margin-bottom:20px">
          <NextAction
            label="Loose end"
            text={`${data.totals.tokens_on_deactivated} API ${data.totals.tokens_on_deactivated === 1 ? 'token belongs' : 'tokens belong'} to a deactivated account. Deactivating already stops them at login, but they are not revoked. Reactivating the account would bring them back. Revoke to close that off.`}
            action="Review tokens"
            href="/settings/api-tokens"
          />
        </div>
      {/if}

      <div class={data.view === 'cards' ? 'both' : undefined}>
        <section aria-labelledby="people">
          <div class="head">
            <h2 class="v2-section" id="people">People</h2>
            <ViewSwitch
              url={page.url}
              current={data.view}
              views={[
                { key: 'cards', label: 'Cards', icon: LayoutGrid },
                { key: 'table', label: 'Table', icon: Table2 }
              ]}
            />
          </div>
          {#if data.view === 'cards'}
            <ul class="v2-tiles" style="padding-inline:0">
              {#each people as m (m.id)}
                <li class="v2-tile" class:v2-off={!m.is_active}>
                  <div class="v2-tile-head">
                    <Avatar name={m.name} size={32} />
                    <div class="v2-line-body">
                      <span class="v2-line-title">{m.name}{m.is_you ? ', you' : ''}</span>
                      <span class="v2-line-meta" title={m.email}>{m.email}</span>
                    </div>
                    <Pill tone={m.is_active ? ROLE_TONE[m.role] : 'slate'}>
                      {m.is_active ? ROLE_LABEL[m.role] : 'Deactivated'}
                    </Pill>
                  </div>
                  <span class="v2-line-meta" title={m.teams.join(', ')}>
                    {m.teams.length ? m.teams.join(', ') : 'In no team'}
                  </span>
                  <div class="v2-tile-foot">
                    <span class:unseen={!m.last_login}>
                      {m.last_login ? `Signed in ${relativeDays(m.last_login)}` : 'Never signed in'}
                    </span>
                    {#if m.active_token_count}
                      <a href={resolve('settings/api-tokens')} class="tokens">
                        <KeyRound size={12} aria-hidden="true" />
                        {m.active_token_count}
                        {plural(m.active_token_count, 'token', 'tokens')}
                      </a>
                    {/if}
                    {#if !m.is_you}
                      <span style="margin-left:auto">
                        <ActionMenu label="Manage" about={m.name}>
                          <li>{@render roles(m)}</li>
                          <li>{@render access(m)}</li>
                        </ActionMenu>
                      </span>
                    {/if}
                  </div>
                </li>
              {/each}
            </ul>
          {:else}
            <div class="v2-table-wrap" style="margin-bottom:26px">
              <table class="v2-table people">
                <thead>
                  <tr>
                    <th>Person</th>
                    <th>Role</th>
                    <th>Teams</th>
                    <th data-m="hide" data-from="1280">Tokens</th>
                    <th class="v2-r">Last signed in</th>
                    <th class="v2-r">Manage</th>
                  </tr>
                </thead>
                <tbody>
                  {#each [...data.active, ...data.inactive] as m (m.id)}
                    <tr class:v2-off={!m.is_active}>
                      <td>
                        <span style="display:flex;gap:9px;align-items:center">
                          <Avatar name={m.name} size={27} />
                          <span style="min-width:0">
                            <span class="v2-table-primary">
                              {m.name}{#if m.is_you}<span class="v2-sub" style="font-weight:400">
                                  , you
                                </span>{/if}
                            </span>
                            <span class="v2-table-secondary" style="display:block">{m.email}</span>
                          </span>
                        </span>
                      </td>
                      <td data-m="tag">
                        <Pill tone={m.is_active ? ROLE_TONE[m.role] : 'slate'}>
                          {ROLE_LABEL[m.role]}
                        </Pill>
                        {#if !m.is_active}
                          <span class="v2-table-secondary" style="display:block">Deactivated</span>
                        {/if}
                      </td>
                      <td class="v2-wrap">
                        {#if m.teams.length}
                          {m.teams.join(', ')}
                        {:else}
                          <span class="v2-muted">—</span>
                        {/if}
                      </td>
                      <td data-m="hide" data-from="1280">
                        {#if m.active_token_count}
                          <a
                            href={resolve('settings/api-tokens')}
                            style="display:inline-flex;gap:5px;align-items:center;color:{m.is_active
                              ? 'inherit'
                              : 'var(--v2-clay)'};font-weight:{m.is_active ? 400 : 600}"
                          >
                            <KeyRound size={13} />
                            <span class="v2-num">{m.active_token_count}</span>
                          </a>
                        {:else}
                          <span class="v2-muted">—</span>
                        {/if}
                      </td>
                      <td class="v2-r">
                        {#if m.last_login}
                          {relativeDays(m.last_login)}
                        {:else}
                          <span style="color:var(--v2-clay);font-weight:600">never</span>
                        {/if}
                      </td>
                      <td class="v2-r">
                        {#if m.is_you}
                          <span class="v2-muted" style="font-size:var(--v2-text-xs)">—</span>
                        {:else}
                          <span
                            style="display:inline-flex;gap:6px;justify-content:flex-end;flex-wrap:wrap"
                          >
                            {@render roles(m)}
                            {@render access(m)}
                          </span>
                        {/if}
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          {/if}
        </section>

        <section aria-labelledby="teams">
          <div class="head">
            <h2 class="v2-section" id="teams">Teams</h2>
            <button class="v2-btn v2-btn-sm" disabled={busy} onclick={() => (editingTeam = 'new')}>
              New team
            </button>
          </div>
          <div class="v2-card" style="overflow:hidden;margin-bottom:14px">
            {#if editingTeam === 'new'}{@render teamForm(null, '', [])}{/if}
            {#each data.teams as t (t.id)}
              <div class="v2-setting">
                <div class="v2-setting-body">
                  <b>{t.name}</b>
                  <span class="v2-sub" style="font-size:var(--v2-text-xs)">{t.description}</span>
                </div>
                <span class="v2-sub v2-num" style="font-size:var(--v2-text-sm)">
                  {t.member_ids.length}
                  {t.member_ids.length === 1 ? 'member' : 'members'}
                </span>
                <button
                  class="v2-btn v2-btn-sm"
                  aria-label="Edit team {t.name}"
                  disabled={busy}
                  onclick={() => (editingTeam = editingTeam === t.id ? null : t.id)}
                >
                  Edit
                </button>
              </div>
              {#if editingTeam === t.id}{@render teamForm(t.id, t.name, t.member_ids)}{/if}
            {:else}
              <div class="v2-setting">
                <span class="v2-sub" style="font-size:var(--v2-text-sm)">No teams yet.</span>
              </div>
            {/each}
          </div>
        </section>
      </div>

      <p class="v2-sub" style="font-size:var(--v2-text-xs)">
        A member works on their own records. A manager also reads and edits the records of everyone
        in the teams they belong to. Admins see everything, invite people, change roles and edit org
        settings. Nobody can change their own role, and the last admin cannot be deactivated.
        Joining a team adds a person to the records that team is on, and leaving it takes them off.
      </p>
    </div>
  </div>
{/if}

<style>
  .people td {
    padding-block: 6px;
  }
  .both {
    display: grid;
    grid-template-columns: minmax(0, 2.2fr) minmax(0, 1fr);
    gap: 20px;
  }
  @media (max-width: 1100px) {
    .both {
      grid-template-columns: minmax(0, 1fr);
      gap: 0;
    }
  }
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    min-height: 34px;
    margin-bottom: 8px;
  }
  .inline {
    display: inline-flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 6px;
  }
  .unseen {
    color: var(--v2-clay);
    font-weight: 600;
  }
  .tokens {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    min-height: 24px;
    color: inherit;
  }
  .team-form {
    display: grid;
    gap: 10px;
    padding: 14px 15px;
    border-bottom: 1px solid var(--v2-line);
  }
  .team-form fieldset {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
    max-height: 300px;
    overflow-y: auto;
    border: 0;
    margin: 0;
    padding: 0;
  }
  .team-person {
    display: flex;
    align-items: center;
    gap: 9px;
    min-height: var(--v2-tap);
    font-size: var(--v2-text-md);
  }
</style>

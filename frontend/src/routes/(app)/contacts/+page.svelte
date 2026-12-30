<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { page } from '$app/state';
  import { makeReportHref } from '#lib/v2/custom-reports.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import BulkActionBar from '#lib/v2/components/BulkActionBar.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { count, plural, relativeDays } from '#lib/v2/format.js';
  import { contactBulkActions } from '#lib/v2/bulk.js';
  import { BulkSelection } from '#lib/v2/bulk-selection.svelte.js';
  import ContactImportDrawer from '#lib/components/contacts/ContactImportDrawer.svelte';
  import {
    ChartColumn,
    Download,
    Ellipsis,
    LayoutGrid,
    Mail,
    Phone,
    PhoneOff,
    Plus,
    Table2,
    Upload,
    Users
  } from '@lucide/svelte';
  import { isOn } from '#lib/v2/modules.js';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageData, PageProps } from './$types';

  let { data }: PageProps = $props();

  let contacts = $derived(data.contacts);
  let leadsOn = $derived(isOn(data.modules, 'leads'));
  let totals = $derived(data.totals);
  let importOpen = $state(false);

  const bulk = new BulkSelection(
    () => contacts,
    () => ({ url: `${resolve('api/bulk-ids/contacts')}${page.url.search}`, total: totals.count })
  );
  let bulkActions = $derived(
    contactBulkActions({ people: data.people, tags: data.tags, teams: data.teams })
  );

  $effect(() =>
    rememberQueue(
      {
        label: 'Contacts',
        back: page.url.pathname + page.url.search,
        hrefs: data.contacts.map((row) => `/contacts/${row.id}`)
      },
      sessionStorage
    )
  );
</script>

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    Showing <span class="v2-num">{contacts.length}</span> of
    <span class="v2-num">{count(totals.count)}</span>
  </p>
{/snippet}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={data.view}
    views={[
      { key: 'cards', label: 'Cards', icon: LayoutGrid },
      { key: 'table', label: 'Table', icon: Table2 }
    ]}
  />
{/snippet}

{#snippet pick(c: PageData['contacts'][number])}
  <label class="v2-pick">
    <input
      type="checkbox"
      aria-label={`Select ${c.name}`}
      checked={bulk.has(c.id)}
      onchange={() => bulk.toggle(c.id)}
    />
  </label>
{/snippet}

<PageHeader title="Contacts">
  {#snippet sub()}
    <span class="v2-num">{count(totals.count)}</span>
    {plural(totals.count, 'person', 'people')}
    {#if !data.includeInactive && totals.inactive}
      · <span class="v2-num">{count(totals.inactive)}</span> inactive hidden
    {/if}
    {#if totals.do_not_call}
      · <span class="v2-num">{count(totals.do_not_call)}</span> do not call
    {/if}
  {/snippet}
  {#snippet actions()}
    <ActionMenu label="More" icon={Ellipsis}>
      <li>
        {#if data.includeInactive}
          <a href={resolve('contacts')}><Users />Hide inactive</a>
        {:else}
          <a href={resolve('contacts?inactive=1')}><Users />Show inactive</a>
        {/if}
      </li>
      <li><button type="button" onclick={() => (importOpen = true)}><Upload />Import</button></li>
      <!-- The page's own query string: the export rebuilds the same API query
           from it, so the file holds every row this list would page through. -->
      <li>
        <a href="{resolve('api/contacts/export')}?{page.url.searchParams}" data-sveltekit-reload>
          <Download />Export
        </a>
      </li>
      <li>
        <a href={resolve(asInternalPath(makeReportHref('contacts', page.url.searchParams)))}>
          <ChartColumn />Make a report
        </a>
      </li>
    </ActionMenu>
    <a class="v2-btn v2-btn-primary" href={resolve('contacts/new')}><Plus />New contact</a>
  {/snippet}
</PageHeader>

{#if bulk.banner}
  <p class="v2-sub v2-pad" role="status" style="font-size:var(--v2-text-sm);margin:8px 0 0">
    {bulk.banner}
  </p>
{/if}
{#if bulk.ids.length > 0}
  <BulkActionBar {bulk} actions={bulkActions} />
{/if}

<FilterBar
  page="contacts"
  url={page.url}
  people={data.people}
  tags={data.tags}
  meId={data.meId}
  saved={data.savedViews}
  meta="Most recently added first"
  trailing={layoutSwitch}
/>

<div class="v2-scroll">
  {#if contacts.length === 0}
    <EmptyState
      title="No contacts yet"
      body={leadsOn
        ? 'A contact is a person at an account. Convert a lead, or add one directly and attach them to the account they work for.'
        : 'A contact is a person at an account. Add one and attach them to the account they work for.'}
    >
      {#snippet icon()}<Users size={21} />{/snippet}
      {#snippet actions()}
        <a class="v2-btn v2-btn-primary" href={resolve('contacts/new')}>New contact</a>
        <button class="v2-btn" onclick={() => (importOpen = true)}>Import</button>
        {#if leadsOn}
          <a class="v2-btn" href={resolve('leads')}>Go to leads</a>
        {/if}
      {/snippet}
    </EmptyState>
  {:else if data.view === 'cards'}
    <ul class="v2-tiles">
      {#each contacts as c (c.id)}
        <li class="v2-tile">
          <div class="v2-tile-head">
            <Avatar name={c.name} size={32} />
            <div class="v2-line-body">
              <a class="v2-line-title" href={resolve(`contacts/${c.id}`)} title={c.name}>
                {c.name}
              </a>
              <span class="v2-line-meta">{c.title || 'No title recorded'}</span>
            </div>
            {@render pick(c)}
          </div>
          <div class="v2-tile-foot">
            <span class="v2-line-body v2-line-meta">
              {c.account?.name || c.organization || 'No account'}
            </span>
            {#if !c.is_active}<Pill tone="slate">Inactive</Pill>{/if}
            {#if c.do_not_call}
              <Pill tone="rust"><PhoneOff size={11} />Do not call</Pill>
            {:else if c.phone}
              <a
                class="v2-btn v2-btn-sm reach"
                href="tel:{c.phone}"
                aria-label="Call {c.name}"
                title={c.phone}
              >
                <Phone />
              </a>
            {/if}
            {#if c.email}
              <a
                class="v2-btn v2-btn-sm reach"
                href="mailto:{c.email}"
                aria-label="Email {c.name}"
                title={c.email}
              >
                <Mail />
              </a>
            {/if}
          </div>
        </li>
      {/each}
    </ul>
    {@render footer()}
  {:else}
    <div class="v2-table-wrap">
      <table class="v2-table v2-rows">
        <thead>
          <tr>
            <th style="width:34px">
              <label class="v2-pick">
                <input
                  type="checkbox"
                  aria-label="Select all loaded"
                  checked={bulk.all}
                  onchange={bulk.toggleAll}
                />
              </label>
            </th>
            <th>Name</th>
            <th>Account</th>
            <th>Reachable on</th>
            <th>Email</th>
            <th data-m="hide" data-from="1280">Owner</th>
            <th class="v2-r" data-from="1280">Updated</th>
          </tr>
        </thead>
        <tbody>
          {#each contacts as c (c.id)}
            <tr>
              <td data-m="lead">
                {@render pick(c)}
              </td>
              <td data-m="title">
                <a
                  class="v2-row-link"
                  href={resolve(`contacts/${c.id}`)}
                  style="display:flex;align-items:center;gap:9px"
                >
                  <Avatar name={c.name} size={26} />
                  <span>
                    <span class="v2-table-primary">{c.name}</span>
                    <span class="v2-table-secondary" style="display:block">
                      {c.title || 'No title recorded'}
                    </span>
                  </span>
                </a>
              </td>
              <td>
                <!--
                  The linked account, not the typed-in company name.
                  `organization` is free text and routinely names a different
                  company from the account this person is attached to, so it
                  appears only where there is no link to show, and says so.
                -->
                {#if c.account}
                  <a href={resolve(`accounts/${c.account.id}`)} style="color:inherit">
                    {c.account.name}
                  </a>
                  {#if c.other_accounts.length}
                    <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                      +{c.other_accounts.length}
                    </span>
                  {/if}
                {:else if c.organization}
                  <span class="v2-muted" title="Typed in, not linked to an account">
                    {c.organization}
                  </span>
                {:else}
                  <span class="v2-muted">—</span>
                {/if}
              </td>
              <td>
                <!--
                  Two different facts, so two different marks. "Do not call" is
                  a rule about how you may contact this person; inactive is a
                  fact about whether they still work there.
                -->
                <span style="display:inline-flex;gap:6px;align-items:center">
                  {#if c.do_not_call}
                    <Pill tone="rust"><PhoneOff size={11} />Do not call</Pill>
                  {:else if c.phone}
                    <span class="v2-num" style="font-size:var(--v2-text-sm)">{c.phone}</span>
                  {:else}
                    <span class="v2-muted">No phone</span>
                  {/if}
                  {#if !c.is_active}
                    <Pill tone="slate">Inactive</Pill>
                  {/if}
                </span>
              </td>
              <td>
                {#if c.email}
                  <a class="email" href="mailto:{c.email}">{c.email}</a>
                {:else}
                  <span class="v2-muted">No email</span>
                {/if}
              </td>
              <td data-m="hide" data-from="1280">
                {#if c.owner}
                  <Avatar name={c.owner} size={26} labelled />
                {:else}
                  <span class="v2-muted">Unassigned</span>
                {/if}
              </td>
              <td class="v2-r v2-muted" data-from="1280">
                <!--
                  When the record was last edited, which is all the CRM knows.
                  The mock sorted and coloured this column by `last_activity_at`,
                  when somebody last spoke to this person. Nothing stores that.
                -->
                {c.updated_at ? relativeDays(c.updated_at) : '—'}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {@render footer()}
  {/if}
</div>

<ContactImportDrawer bind:open={importOpen} />

<style>
  .email {
    color: inherit;
  }
  /* A long address gives way before the table has to scroll. */
  @media (min-width: 769px) and (max-width: 1279px) {
    .email {
      display: block;
      max-width: 20vw;
      overflow: hidden;
      text-overflow: ellipsis;
    }
  }
  .reach {
    min-width: 30px;
    padding-inline: 0;
    justify-content: center;
  }
  @media (max-width: 768px) {
    .reach {
      min-width: 44px;
    }
  }
</style>

<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { page } from '$app/state';
  import { makeReportHref } from '#lib/v2/custom-reports.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import LeadImportDrawer from '#lib/components/leads/LeadImportDrawer.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import BulkActionBar from '#lib/v2/components/BulkActionBar.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { moneyEach, count, plural } from '#lib/v2/format.js';
  import { accountBulkActions } from '#lib/v2/bulk.js';
  import { BulkSelection } from '#lib/v2/bulk-selection.svelte.js';
  import { activeChips, activePresetKey } from '#lib/v2/filters.js';
  import {
    ChartColumn,
    Download,
    Ellipsis,
    Plus,
    Upload,
    Building2,
    LayoutGrid,
    Table2
  } from '@lucide/svelte';
  import { isOn } from '#lib/v2/modules.js';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageData, PageProps } from './$types';

  let { data }: PageProps = $props();

  let importOpen = $state(false);

  let accounts = $derived(data.accounts);
  let totals = $derived(data.totals);
  let dealsOn = $derived(isOn(data.modules, 'deals'));
  let invoicesOn = $derived(isOn(data.modules, 'invoices'));
  let ticketsOn = $derived(isOn(data.modules, 'tickets'));
  let leadsOn = $derived(isOn(data.modules, 'leads'));

  /**
   * Whether the view is actually narrowed, rather than merely carrying a query
   * string. `page.url.search` alone is the wrong test: it fires on any param,
   * including ones that are not filters at all. `'all'` is this page's
   * empty-params preset, its declared default, so any other preset counts as
   * filtered even when it sets no field a chip would show.
   */
  let isFiltered = $derived(
    activeChips('accounts', page.url, { people: data.people, tags: data.tags }).length > 0 ||
      activePresetKey('accounts', page.url, data.meId) !== 'all'
  );

  const bulk = new BulkSelection(
    () => accounts,
    () => ({ url: `${resolve('api/bulk-ids/accounts')}${page.url.search}`, total: totals.count })
  );
  let bulkActions = $derived(
    accountBulkActions({ people: data.people, tags: data.tags, teams: data.teams })
  );

  $effect(() =>
    rememberQueue(
      {
        label: 'Accounts',
        back: page.url.pathname + page.url.search,
        hrefs: data.accounts.map((row) => `/accounts/${row.id}`)
      },
      sessionStorage
    )
  );
</script>

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    {#if totals.shown < totals.count}
      Showing <span class="v2-num">{totals.shown}</span> of
      <span class="v2-num">{count(totals.count)}</span>
    {:else}
      Showing all <span class="v2-num">{count(totals.count)}</span>
    {/if}
    {#if totals.inactive}
      · <span class="v2-num">{totals.inactive}</span> inactive not shown
    {/if}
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

{#snippet pick(a: PageData['accounts'][number])}
  <label class="v2-pick">
    <input
      type="checkbox"
      aria-label={`Select ${a.name}`}
      checked={bulk.has(a.id)}
      onchange={() => bulk.toggle(a.id)}
    />
  </label>
{/snippet}

{#snippet figure(
  label: string,
  amounts: { currency: string; amount: number }[] | null,
  late = false
)}
  <div>
    <dt>{label}</dt>
    <dd class="v2-num" class:v2-late={late && amounts?.length} class:v2-muted={!amounts?.length}>
      {amounts?.length ? moneyEach(amounts) : '—'}
    </dd>
  </div>
{/snippet}

<PageHeader title="Accounts">
  {#snippet sub()}
    <!-- The count is the size of the whole result set, not of this page. -->
    <span class="v2-num">{count(totals.count)}</span>
    {plural(totals.count, 'account', 'accounts')}
    <!-- `customers` is counted from the rows actually loaded, because the
         accounts endpoint returns no aggregate for it (see the note in
         `lib/server/v2/accounts.js`). Printing it beside a whole-set count
         when only one page is loaded states a smaller number as though it
         covered everything, so it is shown only when this page IS the whole
         set. A figure that disappears beats a figure that is wrong. -->
    {#if dealsOn && (totals.shown ?? 0) >= (totals.count ?? 0)}
      · <span class="v2-num">{count(totals.customers)}</span> with a deal won
    {/if}
  {/snippet}
  {#snippet actions()}
    <!-- The page's own query string: the export rebuilds the same API query
         from it, so the file holds every row this list would page through. -->
    <ActionMenu label="More" icon={Ellipsis}>
      <li><button type="button" onclick={() => (importOpen = true)}><Upload />Import</button></li>
      <li>
        <a href="{resolve('api/accounts/export')}?{page.url.searchParams}" data-sveltekit-reload>
          <Download />Export
        </a>
      </li>
      <li>
        <a href={resolve(asInternalPath(makeReportHref('accounts', page.url.searchParams)))}>
          <ChartColumn />Make a report
        </a>
      </li>
    </ActionMenu>
    <a class="v2-btn v2-btn-primary" href={resolve('accounts/new')}><Plus />New account</a>
  {/snippet}
</PageHeader>

{#if isFiltered}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-xs);margin:8px 0 0">
    These numbers describe the filtered list.
  </p>
{/if}

{#if bulk.banner}
  <p class="v2-sub v2-pad" role="status" style="font-size:var(--v2-text-sm);margin:8px 0 0">
    {bulk.banner}
  </p>
{/if}
{#if bulk.ids.length > 0}
  <BulkActionBar {bulk} actions={bulkActions} />
{/if}

<FilterBar
  page="accounts"
  url={page.url}
  people={data.people}
  tags={data.tags}
  meId={data.meId}
  saved={data.savedViews}
  meta={dealsOn ? 'Sorted by revenue won' : null}
  trailing={layoutSwitch}
/>

<LeadImportDrawer bind:open={importOpen} entity="accounts" singular="account" plural="accounts" />

<div class="v2-scroll">
  {#if accounts.length === 0}
    <EmptyState
      title="No accounts yet"
      body={leadsOn
        ? 'An account is a company you sell to. One appears automatically the first time you convert a lead, or you can add one directly.'
        : 'An account is a company you sell to. Add the first one to get started.'}
    >
      {#snippet icon()}<Building2 size={21} />{/snippet}
      {#snippet actions()}
        <a class="v2-btn v2-btn-primary" href={resolve('accounts/new')}>New account</a>
        <button class="v2-btn" onclick={() => (importOpen = true)}>Import</button>
        {#if leadsOn}
          <a class="v2-btn" href={resolve('leads')}>Go to leads</a>
        {/if}
      {/snippet}
    </EmptyState>
  {:else if data.view === 'cards'}
    <ul class="v2-tiles">
      {#each accounts as a (a.id)}
        <li class="v2-tile">
          <div class="v2-tile-head">
            <Avatar name={a.name} size={30} />
            <div class="v2-line-body">
              <a class="v2-line-title" href={resolve(`accounts/${a.id}`)} title={a.name}>
                {a.name}
              </a>
              <span class="v2-line-meta">
                {[a.industry, a.city].filter(Boolean).join(' · ') || 'No address'}
              </span>
            </div>
            {@render pick(a)}
          </div>
          {#if dealsOn || invoicesOn}
            <dl class="figures">
              {#if dealsOn}
                {@render figure('Won', a.won_by_currency)}
                {@render figure('Open deals', a.pipeline_by_currency)}
              {/if}
              {#if invoicesOn}{@render figure('Past due', a.overdue_by_currency, true)}{/if}
            </dl>
          {/if}
          {#if ticketsOn && a.open_tickets}
            <div class="v2-tile-foot">
              {a.open_tickets} open {plural(a.open_tickets, 'ticket', 'tickets')}
            </div>
          {/if}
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
            <th>Account</th>
            <th data-from="1280">Industry</th>
            {#if dealsOn}
              <th class="v2-r">Won</th>
              <th class="v2-r">Open pipeline</th>
            {/if}
            {#if invoicesOn}<th class="v2-r">Past due</th>{/if}
            {#if ticketsOn}<th>Tickets</th>{/if}
          </tr>
        </thead>
        <tbody>
          {#each accounts as a (a.id)}
            <tr>
              <td data-m="lead">
                {@render pick(a)}
              </td>
              <td data-m="title">
                <a class="v2-row-link" href={resolve(`accounts/${a.id}`)}>
                  <div class="v2-table-primary">{a.name}</div>
                  <div class="v2-table-secondary">
                    {[a.city, a.country_display].filter(Boolean).join(', ') || 'No address'}
                  </div>
                </a>
              </td>
              <td
                class="v2-muted"
                data-m="hide"
                data-from="1280"
                style="font-size:var(--v2-text-sm)"
              >
                {a.industry || '—'}
              </td>
              <!-- All four figures are computed by the API over the whole
                   related set, never derived from the rows on screen. Money is
                   one amount per currency, never added across currencies. -->
              {#if dealsOn}
                <td class="v2-r v2-num" data-m="hide">
                  {a.won_by_currency?.length ? moneyEach(a.won_by_currency) : '—'}
                </td>
                <!-- Labelled on a phone: without the header row, two money
                   columns side by side are two unattributed numbers. -->
                <td class="v2-r v2-num" data-l="Pipeline">
                  {a.pipeline_by_currency?.length ? moneyEach(a.pipeline_by_currency) : '—'}
                </td>
              {/if}
              {#if invoicesOn}
                <td
                  class="v2-r v2-num"
                  data-l="Past due"
                  style={a.overdue_by_currency?.length
                    ? 'color:var(--v2-rust);font-weight:600'
                    : ''}
                >
                  {a.overdue_by_currency?.length ? moneyEach(a.overdue_by_currency) : '—'}
                </td>
              {/if}
              {#if ticketsOn}
                <td>
                  {#if a.open_tickets}
                    <Pill tone="slate">{a.open_tickets} open</Pill>
                  {:else}
                    <span class="v2-muted">—</span>
                  {/if}
                </td>
              {/if}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {@render footer()}
  {/if}
</div>

<style>
  .figures {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 4px 10px;
    margin: 0;
  }
  dt {
    font-size: var(--v2-text-xs);
    color: var(--v2-slate);
  }
  dd {
    margin: 0;
    font-size: var(--v2-text-md);
    font-weight: 600;
  }
</style>

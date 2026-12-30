<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { page } from '$app/state';
  import { makeReportHref } from '#lib/v2/custom-reports.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SectionTabs from '#lib/v2/components/SectionTabs.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import SplitView from '#lib/v2/components/SplitView.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import BulkActionBar from '#lib/v2/components/BulkActionBar.svelte';
  import { ticketBulkActions } from '#lib/v2/bulk.js';
  import { BulkSelection } from '#lib/v2/bulk-selection.svelte.js';
  import { count, shortAge } from '#lib/v2/format.js';
  import { PRIORITY_TONE, CASE_STATUS_TONE } from '#lib/v2/enums.js';
  import TicketImportDrawer from '#lib/components/tickets/TicketImportDrawer.svelte';
  import { isNarrowed } from '#lib/v2/filters.js';
  import {
    ChartColumn,
    Columns3,
    Download,
    Ellipsis,
    LifeBuoy,
    PanelLeft,
    Plus,
    Table2,
    Upload
  } from '@lucide/svelte';
  import { isOn, labelOf } from '#lib/v2/modules.js';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageData, PageProps } from './$types';

  let { data }: PageProps = $props();

  let tickets = $derived(data.tickets);
  let totals = $derived(data.totals);

  const bulk = new BulkSelection(() => tickets);
  let bulkActions = $derived(ticketBulkActions({ people: data.people, tags: data.tags }));
  let importOpen = $state(false);

  /**
   * How the first-reply clock stands.
   *
   * The deadline arrives from the server, where it is walked through the org's
   * business calendar and pushed forward by any time the ticket spent waiting
   * on the customer. Recomputing it here from `opened_at + hours`, which is
   * what the mock did, would put a second, quietly different answer on the
   * same screen.
   *
   * A progress bar only means something while there is still time on the
   * clock. Past the deadline a bar pinned at 100% says nothing about how bad
   * it is, so we stop drawing one and say how far over it went instead.
   */
  function responsePressure(t: PageData['tickets'][number]): {
    state: 'met' | 'none' | 'breached' | 'running';
    label: string;
    tone: keyof typeof TONE_VAR;
    pct?: number;
  } {
    if (t.first_response_at) {
      const took =
        (new Date(t.first_response_at).getTime() - new Date(t.opened_at).getTime()) / 6e4;
      return { state: 'met', label: `Met in ${fmtMins(took)}`, tone: 'moss' };
    }
    if (!t.first_response_deadline) {
      return { state: 'none', label: 'No target', tone: 'slate' };
    }
    const now = Date.now();
    const opened = new Date(t.opened_at).getTime();
    const due = new Date(t.first_response_deadline).getTime();
    if (now >= due) {
      return { state: 'breached', label: `${fmtMins((now - due) / 6e4)} over`, tone: 'rust' };
    }
    const pct = Math.max(0, Math.min(100, Math.round(((now - opened) / (due - opened)) * 100)));
    return {
      state: 'running',
      pct,
      label: `${fmtMins((due - now) / 6e4)} left`,
      tone: pct >= 75 ? 'rust' : pct >= 50 ? 'clay' : 'slate'
    };
  }

  function fmtMins(m: number) {
    const n = Math.max(0, Math.round(m));
    if (n < 60) return `${n}m`;
    if (n < 1440) return `${Math.round(n / 60)}h`;
    return `${Math.round(n / 1440)}d`;
  }

  const TONE_VAR = {
    moss: 'var(--v2-moss)',
    rust: 'var(--v2-rust)',
    clay: 'var(--v2-clay)',
    slate: 'var(--v2-slate)'
  };

  type Ticket = PageData['tickets'][number];

  $effect(() =>
    rememberQueue(
      {
        label: 'Tickets',
        back: page.url.pathname + page.url.search,
        hrefs: tickets.map((row) => `/tickets/${row.id}`)
      },
      sessionStorage
    )
  );
</script>

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    Showing <span class="v2-num">{tickets.length}</span> of
    <span class="v2-num">{count(totals.count)}</span>
    {#if !data.showAll}
      · <a href={resolve('tickets?all=1')} style="color:inherit">include closed</a>
    {:else}
      · <a href={resolve('tickets')} style="color:inherit">open only</a>
    {/if}
  </p>
{/snippet}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={data.view}
    views={[
      { key: 'preview', label: 'Preview', icon: PanelLeft },
      { key: 'table', label: 'Table', icon: Table2 },
      { key: 'board', label: 'Board', icon: Columns3, href: '/tickets/board' }
    ]}
  />
{/snippet}

{#snippet pick(t: Ticket, tabindex = 0)}
  <label class="v2-pick">
    <input
      type="checkbox"
      {tabindex}
      aria-label={`Select ${t.name}`}
      checked={bulk.has(t.id)}
      onchange={() => bulk.toggle(t.id)}
    />
  </label>
{/snippet}

{#snippet row(t: Ticket)}
  {@const p = responsePressure(t)}
  <span style="display:flex;gap:8px;align-items:baseline">
    <span class="v2-line-title" style="flex:1">{t.name}</span>
    <span class="v2-line-end" style="color:{TONE_VAR[p.tone]}">{p.label}</span>
  </span>
  <span class="v2-line-meta">
    {[t.priority, t.status, t.account?.name, t.assignee ?? 'Unassigned']
      .filter(Boolean)
      .join(' · ')}
  </span>
{/snippet}

{#snippet preview(t: Ticket)}
  {@const p = responsePressure(t)}
  <div class="v2-peek">
    <h2>{t.name}</h2>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">
      <Pill tone={PRIORITY_TONE[t.priority]}>{t.priority}</Pill>
      <Pill tone={CASE_STATUS_TONE[t.status]}>{t.status}</Pill>
    </div>
    <div class="v2-peek-acts">
      <a class="v2-btn" href={resolve(`tickets/${t.id}`)}>Open and reply</a>
    </div>
    {#if t.description}<p class="v2-peek-text">{t.description}</p>{/if}
    <dl class="v2-kv">
      <dt>First reply</dt>
      <dd style="color:{TONE_VAR[p.tone]}">{p.label}</dd>
      <dt>Opened</dt>
      <dd>{shortAge(t.opened_at)} ago</dd>
      <dt>Account</dt>
      <dd>
        {#if t.account}
          <a href={resolve(`accounts/${t.account.id}`)} style="color:inherit">{t.account.name}</a>
        {:else}
          No account
        {/if}
      </dd>
      {#if t.contacts.length}
        <dt>Contacts</dt>
        <dd>{t.contacts.map((c) => c.name).join(', ')}</dd>
      {/if}
      <dt>Type</dt>
      <dd>{t.case_type ?? '—'}</dd>
      <dt>Assignee</dt>
      <dd>{t.assignee ?? 'Unassigned'}</dd>
    </dl>
  </div>
{/snippet}

<PageHeader title="Tickets">
  {#snippet sub()}
    <span class="v2-num">{count(totals.open)}</span> open ·
    <span class="v2-num" style="color:var(--v2-rust)">{totals.urgent}</span> urgent ·
    <!-- Not "breaching today". A breach depends on the org's business calendar
         and is a per-row calculation; nobody having replied yet is a fact the
         queue can establish, and it is the one that decides what to open. -->
    <span class="v2-num">{count(totals.awaiting_reply)}</span> with no reply yet
  {/snippet}
  {#snippet actions()}
    <ActionMenu label="More" icon={Ellipsis}>
      <li><button type="button" onclick={() => (importOpen = true)}><Upload />Import</button></li>
      <!-- The page's own query string: the export rebuilds the same API query
           from it, so the file holds every row this list would page through. -->
      <li>
        <a href="{resolve('api/tickets/export')}?{page.url.searchParams}" data-sveltekit-reload>
          <Download />Export
        </a>
      </li>
      <li>
        <a href={resolve(asInternalPath(makeReportHref('cases', page.url.searchParams)))}>
          <ChartColumn />Make a report
        </a>
      </li>
    </ActionMenu>
    <a class="v2-btn v2-btn-primary" href={resolve('tickets/new')}><Plus />New ticket</a>
  {/snippet}
</PageHeader>

{#if isNarrowed(page.url)}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-xs);margin:8px 0 0">
    These numbers describe the filtered queue.
  </p>
{/if}

<!-- Approvals and Analytics were buttons in this header that went nowhere.
     They are sibling pages, so they belong in a tab strip that also tells you
     which one you are on. -->
<SectionTabs set="tickets" />

{#if bulk.banner}
  <p class="v2-sub v2-pad" role="status" style="font-size:var(--v2-text-sm);margin:8px 0 0">
    {bulk.banner}
  </p>
{/if}
{#if bulk.ids.length > 0}
  <BulkActionBar {bulk} actions={bulkActions} />
{/if}

<FilterBar
  page="tickets"
  url={page.url}
  people={data.people}
  tags={data.tags}
  meId={data.meId}
  saved={data.savedViews}
  meta="First-reply targets come from each ticket's SLA hours"
  trailing={layoutSwitch}
/>

<div class="v2-scroll">
  {#if tickets.length === 0}
    <!-- An empty queue is good news, so it does not read like a failure. -->
    <EmptyState
      title={data.showAll ? 'No tickets here yet' : 'The queue is clear'}
      body={data.showAll
        ? 'Nothing has been raised in this workspace. Tickets arrive here from email, the portal, and anyone who replies to a closed one.'
        : 'Nothing is waiting on your team right now. Closed and rejected tickets are still here. They are just not in the way.'}
    >
      {#snippet icon()}<LifeBuoy size={21} />{/snippet}
      {#snippet actions()}
        <a class="v2-btn v2-btn-primary" href={resolve('tickets/new')}>New ticket</a>
        {#if !data.showAll}
          <a class="v2-btn" href={resolve('tickets?all=1')}>Show closed too</a>
        {/if}
        {#if isOn(data.modules, 'knowledge_base')}
          <a class="v2-btn" href={resolve('solutions')}>
            {labelOf(data.modules, 'knowledge_base')}
          </a>
        {/if}
      {/snippet}
    </EmptyState>
  {:else if data.view === 'preview'}
    <SplitView
      items={tickets}
      label="Tickets"
      href={(t) => `/tickets/${t.id}`}
      {row}
      {preview}
      {pick}
      {footer}
    />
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
            <th>Subject</th>
            <th>Priority</th>
            <th>Status</th>
            <th data-from="1280">Type</th>
            <th>Account</th>
            <th>Assignee</th>
            <th class="v2-r">Age</th>
            <th style="width:130px">First reply</th>
          </tr>
        </thead>
        <tbody>
          {#each tickets as t (t.id)}
            {@const p = responsePressure(t)}
            <tr>
              <td data-m="lead">
                {@render pick(t)}
              </td>
              <td data-m="title">
                <a class="v2-row-link" href={resolve(`tickets/${t.id}`)}>
                  <span class="v2-table-primary">{t.name}</span>
                </a>
              </td>
              <td><Pill tone={PRIORITY_TONE[t.priority]}>{t.priority}</Pill></td>
              <td data-m="tag"><Pill tone={CASE_STATUS_TONE[t.status]}>{t.status}</Pill></td>
              <!-- Nullable on the model and null on plenty of rows, so it says
                   so rather than printing an empty cell. -->
              <td
                class="v2-muted"
                data-m="hide"
                data-from="1280"
                style="font-size:var(--v2-text-sm)"
              >
                {t.case_type ?? '—'}
              </td>
              <td class="v2-muted" style="font-size:var(--v2-text-sm)">
                {#if t.account}
                  <a class="v2-row-link" href={resolve(`accounts/${t.account.id}`)}>
                    {t.account.name}
                  </a>
                {:else}
                  No account
                {/if}
              </td>
              <td data-m="hide">
                {#if t.assignee}
                  <Avatar name={t.assignee} size={26} labelled />
                {:else}
                  <span class="v2-muted" style="font-size:var(--v2-text-sm)">Unassigned</span>
                {/if}
              </td>
              <td class="v2-r v2-num v2-muted" data-m="meta">{shortAge(t.opened_at)}</td>
              <!-- Kept on a phone, unlike the other trailing columns: a running
                   first-reply clock is the one thing in this queue that decides
                   what to open next. It takes its own line so the meter has a
                   width to fill. -->
              <td data-m="bar">
                {#if p.state === 'running'}
                  <div style="display:flex;align-items:center;gap:8px">
                    <span
                      style="flex:1;height:4px;border-radius:3px;background:var(--v2-line);overflow:hidden;display:block"
                    >
                      <i
                        style="display:block;height:100%;width:{p.pct}%;background:{TONE_VAR[
                          p.tone
                        ]}"
                      ></i>
                    </span>
                    <span
                      class="v2-num"
                      style="font-size:var(--v2-text-xs);color:{TONE_VAR[p.tone]}"
                    >
                      {p.label}
                    </span>
                  </div>
                {:else}
                  <span class="v2-num" style="font-size:var(--v2-text-xs);color:{TONE_VAR[p.tone]}">
                    {p.label}
                  </span>
                {/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {@render footer()}
  {/if}
</div>

<TicketImportDrawer bind:open={importOpen} />

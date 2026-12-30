<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { page } from '$app/state';
  import { makeReportHref } from '#lib/v2/custom-reports.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import SplitView from '#lib/v2/components/SplitView.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import BulkActionBar from '#lib/v2/components/BulkActionBar.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import LeadImportDrawer from '#lib/components/leads/LeadImportDrawer.svelte';
  import { money, count, relativeDays, daysSince } from '#lib/v2/format.js';
  import { leadBulkActions } from '#lib/v2/bulk.js';
  import { BulkSelection } from '#lib/v2/bulk-selection.svelte.js';
  import { LEAD_STATUS_LABEL, LEAD_STATUS_TONE, industryLabel } from '#lib/v2/enums.js';
  import { sourceFilterOptions, sourceLabel } from '#lib/v2/lead-sources.js';
  import { secondsSince, spanText } from '#lib/v2/interactions.js';
  import {
    ChartColumn,
    Columns3,
    Download,
    Ellipsis,
    Mail,
    PanelLeft,
    Phone,
    Plus,
    Table2,
    Target,
    Timer,
    Trophy,
    Upload
  } from '@lucide/svelte';
  import { t } from '#lib/terminology.js';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageData, PageProps } from './$types';

  let { data }: PageProps = $props();

  let leads = $derived(data.leads);
  let importOpen = $state(false);
  let totals = $derived(data.totals);

  /* A vertical pack renames this module in the sidebar. Reading the same map
     here keeps the two agreeing, a nav item saying "Enquiries" that opens a
     page headed "Leads" reads as a bug, not as configuration. `t()` falls back
     to the literal, so an org with no terminology sees exactly what it saw
     before. The values are tenant text and render as plain text. */
  let terms = $derived(data.org?.terminology);
  let plural = $derived(t(terms, 'lead.plural', 'Leads'));
  let singular = $derived(t(terms, 'lead.singular', 'lead'));

  /**
   * The same rule the API counts with, so the highlighted rows and the
   * "unworked for more than a week" figure in the header agree. If one moves,
   * move the other, `LeadListView.UNWORKED_AFTER_DAYS`.
   */
  const stale = (lead: { last_contacted: string | null; created_at: string }) =>
    (daysSince(lead.last_contacted ?? lead.created_at) ?? 0) > 7;

  // An API without response tracking ignores `?unanswered=true` and lists every
  // open lead, so the view is only claimed when the rows prove it was applied.
  let asked = $derived(page.url.searchParams.get('unanswered') === 'true');
  let responseOff = $derived(data.responseLive === false);
  let unanswered = $derived(asked && !responseOff);
  let byScore = $derived(data.scoring && page.url.searchParams.get('sort') === 'score');
  let presets = $derived([
    'open',
    ...(responseOff ? [] : ['unanswered']),
    ...(data.scoring ? ['score'] : []),
    'mine'
  ]);

  const waitFor = (lead: { is_unanswered: boolean; waiting_since: string | null }) =>
    lead.is_unanswered && lead.waiting_since ? spanText(secondsSince(lead.waiting_since)) : '';

  const bulk = new BulkSelection(
    () => leads,
    () => ({ url: `${resolve('api/bulk-ids/leads')}${page.url.search}`, total: totals.count })
  );
  let bulkActions = $derived(
    leadBulkActions({ people: data.people, tags: data.tags, teams: data.teams })
  );

  type Lead = PageData['leads'][number];
  const nameOf = (l: Lead) => `${l.first_name} ${l.last_name}`.trim();
  const touch = (l: Lead) => {
    const waiting = waitFor(l);
    if (waiting) return `Waiting ${waiting}`;
    return l.last_contacted ? relativeDays(l.last_contacted) : 'Not contacted';
  };

  $effect(() =>
    rememberQueue(
      {
        label: 'Leads',
        back: page.url.pathname + page.url.search,
        hrefs: data.leads.map((row) => `/leads/${row.id}`)
      },
      sessionStorage
    )
  );
</script>

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    Showing <span class="v2-num">{leads.length}</span> of
    <span class="v2-num">{count(totals.count)}</span>
  </p>
{/snippet}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={data.view}
    views={[
      { key: 'preview', label: 'Preview', icon: PanelLeft },
      { key: 'table', label: 'Table', icon: Table2 },
      { key: 'board', label: 'Board', icon: Columns3, href: '/leads/board' }
    ]}
  />
{/snippet}

{#snippet pick(l: Lead, tabindex = 0)}
  <label class="v2-pick">
    <input
      type="checkbox"
      {tabindex}
      aria-label={`Select ${nameOf(l)}`}
      checked={bulk.has(l.id)}
      onchange={() => bulk.toggle(l.id)}
    />
  </label>
{/snippet}

{#snippet row(l: Lead)}
  <span style="display:flex;gap:8px;align-items:baseline">
    <span class="v2-line-title" style="flex:1">{nameOf(l)}</span>
    <span class="v2-line-end" class:v2-late={stale(l) || waitFor(l)}>{touch(l)}</span>
  </span>
  <span class="v2-line-meta">
    {[
      l.company_name,
      LEAD_STATUS_LABEL[l.status] ?? l.status,
      l.opportunity_amount && money(l.opportunity_amount, l.currency)
    ]
      .filter(Boolean)
      .join(' · ')}
  </span>
{/snippet}

{#snippet preview(l: Lead)}
  <div class="v2-peek">
    <div class="v2-tile-head">
      <Avatar name={nameOf(l)} size={36} />
      <div class="v2-line-body">
        <h2>{nameOf(l)}</h2>
        <span class="v2-line-meta">{[l.job_title, l.company_name].filter(Boolean).join(', ')}</span>
      </div>
      <Pill tone={LEAD_STATUS_TONE[l.status]}>{LEAD_STATUS_LABEL[l.status] ?? l.status}</Pill>
    </div>
    <div class="v2-peek-acts">
      <a class="v2-btn" href={resolve(`leads/${l.id}`)}>Open {singular.toLowerCase()}</a>
      {#if l.phone}<a class="v2-btn" href="tel:{l.phone}"><Phone />Call</a>{/if}
      {#if l.email}<a class="v2-btn" href="mailto:{l.email}"><Mail />Email</a>{/if}
    </div>
    <dl class="v2-kv">
      <dt>Last touch</dt>
      <dd class:v2-late={stale(l) || waitFor(l)}>{touch(l)}</dd>
      <dt>Added</dt>
      <dd>{relativeDays(l.created_at)}</dd>
      <dt>Est. value</dt>
      <dd class="v2-num">
        {l.opportunity_amount ? money(l.opportunity_amount, l.currency) : '—'}
      </dd>
      {#if data.scoring}
        <dt>Score</dt>
        <dd class="v2-num">{l.score ?? '—'}</dd>
      {/if}
      <dt>Source</dt>
      <dd>{sourceLabel(data.sources, l.source) || '—'}</dd>
      <dt>Industry</dt>
      <dd>{industryLabel(l.industry) || '—'}</dd>
      <dt>Phone</dt>
      <dd>{l.phone || '—'}</dd>
      <dt>Email</dt>
      <dd>{l.email || '—'}</dd>
      <dt>Owner</dt>
      <dd>{l.assigned_to || 'Unassigned'}</dd>
    </dl>
  </div>
{/snippet}

<PageHeader title={plural}>
  {#snippet sub()}
    {#if unanswered}
      <span class="v2-num">{count(totals.count)}</span> waiting for a first reply
    {:else}
      <span class="v2-num">{count(totals.count)}</span> open ·
      <span class="v2-num">{totals.unworked_over_a_week}</span> unworked for more than a week
    {/if}
  {/snippet}
  {#snippet actions()}
    <ActionMenu label="More" icon={Ellipsis}>
      {#if !responseOff}
        <li><a href={resolve('leads/response-times')}><Timer />Response time</a></li>
        <li><a href={resolve('leads/outcomes')}><Trophy />Outcomes</a></li>
      {/if}
      <li><button type="button" onclick={() => (importOpen = true)}><Upload />Import</button></li>
      <!-- The page's own query string: the export rebuilds the same API query
           from it, so the file holds every row this list would page through. -->
      <li>
        <a href="{resolve('api/leads/export')}?{page.url.searchParams}" data-sveltekit-reload>
          <Download />Export
        </a>
      </li>
      <li>
        <a href={resolve(asInternalPath(makeReportHref('leads', page.url.searchParams)))}>
          <ChartColumn />Make a report
        </a>
      </li>
    </ActionMenu>
    <a class="v2-btn v2-btn-primary" href={resolve('leads/new')}><Plus />New {singular}</a>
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
  page="leads"
  url={page.url}
  people={data.people}
  tags={data.tags}
  sources={sourceFilterOptions(data.sources)}
  meId={data.meId}
  saved={data.savedViews}
  onlyPresets={presets}
  meta={byScore
    ? 'Highest score first'
    : unanswered
      ? 'Longest wait first'
      : 'Least recently touched first'}
  trailing={layoutSwitch}
/>

{#if asked && responseOff}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);margin:10px 0 0">
    Unanswered leads are not available here, so this lists every open lead.
  </p>
{/if}

<LeadImportDrawer
  bind:open={importOpen}
  singular={singular.toLowerCase()}
  plural={plural.toLowerCase()}
/>

<div class="v2-scroll">
  {#if leads.length === 0 && unanswered}
    <EmptyState
      title="Nobody is waiting"
      body="A lead waits here from the moment it arrives, or enquires again, until someone logs an outgoing call, message, email or meeting on it."
    >
      {#snippet icon()}<Timer size={21} />{/snippet}
    </EmptyState>
  {:else if leads.length === 0}
    <EmptyState
      title="No {plural.toLowerCase()} yet"
      body="A lead is somebody who might buy, before you know enough to call it a deal. Import a list, or add the last person who emailed you."
    >
      {#snippet icon()}<Target size={21} />{/snippet}
      {#snippet actions()}
        <a class="v2-btn v2-btn-primary" href={resolve('leads/new')}>New {singular}</a>
        <button class="v2-btn" onclick={() => (importOpen = true)}>Import</button>
      {/snippet}
    </EmptyState>
  {:else if data.view === 'preview'}
    <SplitView
      items={leads}
      label={plural}
      href={(l) => `/leads/${l.id}`}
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
            <th>Lead</th>
            <th>Company</th>
            <th>Status</th>
            {#if data.scoring}<th class="v2-r">Score</th>{/if}
            <th data-from="1440">Source</th>
            <th class="v2-r">Est. value</th>
            <th>{unanswered ? 'Waiting' : 'Last touch'}</th>
            <th data-from="1280">Owner</th>
          </tr>
        </thead>
        <tbody>
          {#each leads as l (l.id)}
            <tr>
              <td data-m="lead">
                {@render pick(l)}
              </td>
              <td data-m="title">
                <a class="v2-row-link" href={resolve(`leads/${l.id}`)}>
                  <div class="v2-table-primary">{l.first_name} {l.last_name}</div>
                  <div class="v2-table-secondary">{l.job_title}</div>
                </a>
              </td>
              <td>
                {l.company_name}
                <span class="v2-table-secondary" data-m="hide" data-from="1440">
                  {industryLabel(l.industry)}
                </span>
              </td>
              <td data-m="tag">
                <Pill tone={LEAD_STATUS_TONE[l.status]}>
                  {LEAD_STATUS_LABEL[l.status] ?? l.status}
                </Pill>
              </td>
              {#if data.scoring}
                <td class="v2-r v2-num"><span class="score-label">Score</span>{l.score}</td>
              {/if}
              <td
                class="v2-muted"
                data-m="hide"
                data-from="1440"
                style="font-size:var(--v2-text-sm)"
              >
                {sourceLabel(data.sources, l.source)}
              </td>
              <td class="v2-r v2-num">
                {l.opportunity_amount ? money(l.opportunity_amount, l.currency) : '—'}
              </td>
              <!--
              `last_contacted` is the only touch the model records. Lead has
              no aging chain: rotting days live on a deal's DealStage, and
              get_aging_status() is Opportunity-only. Where it is null the
              cell says so and falls back to how long the lead has been
              sitting, rather than substituting `updated_at`: an edit is not a
              conversation, and a column that quietly counts them stops being
              worth reading.
            -->
              <td class:v2-muted={!stale(l) && !waitFor(l)} class:overdue={stale(l) || waitFor(l)}>
                {#if waitFor(l)}
                  Waiting {waitFor(l)}
                {:else if l.last_contacted}
                  {relativeDays(l.last_contacted)}
                {:else}
                  <div>Not contacted</div>
                  <!-- Stacked, matching the Company cell. Inline, these two ran
                       together into "Not contactedadded 64 days ago". -->
                  <div class="v2-table-secondary" data-m="hide" data-from="1280">
                    added {relativeDays(l.created_at)}
                  </div>
                {/if}
              </td>
              <td data-m="hide" data-from="1280">
                <Avatar name={l.assigned_to} size={26} labelled />
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {@render footer()}
  {/if}
</div>

<style>
  /* A colour and a weight, not an inline style. The cell already carries a
     class for the ordinary case and the two should be stated the same way. */
  .overdue {
    color: var(--v2-rust);
    font-weight: 600;
  }
  /* The column heading says it, until the row becomes a card. */
  .score-label {
    display: none;
  }
  @media (max-width: 768px) {
    .score-label {
      display: inline;
      margin-right: 0.5ch;
    }
  }
</style>

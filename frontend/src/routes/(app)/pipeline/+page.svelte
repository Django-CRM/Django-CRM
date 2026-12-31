<script lang="ts">
  import { SvelteURLSearchParams } from 'svelte/reactivity';
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { page } from '$app/state';
  import { makeReportHref } from '#lib/v2/custom-reports.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import LeadImportDrawer from '#lib/components/leads/LeadImportDrawer.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import StageMeter from '#lib/v2/components/StageMeter.svelte';
  import PipelineSwitcher from '#lib/v2/components/PipelineSwitcher.svelte';
  import BulkActionBar from '#lib/v2/components/BulkActionBar.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { money, moneyEach, sumByCurrency, count, plural, shortDate } from '#lib/v2/format.js';
  import { dealBulkActions } from '#lib/v2/bulk.js';
  import { BulkSelection } from '#lib/v2/bulk-selection.svelte.js';
  import { dealNextStep } from '#lib/v2/deal-next-step.js';
  import { isCardSteps, stepsLabel, type CardSteps } from '#lib/v2/deal-steps.js';
  import { isOn } from '#lib/v2/modules.js';
  import { AGING_TONE, AGING_LABEL } from '#lib/v2/enums.js';
  import { activeChips, activePresetKey, withParams } from '#lib/v2/filters.js';
  import { stageGroups } from '#lib/v2/lanes.js';
  import { sourceFilterOptions } from '#lib/v2/lead-sources.js';
  import {
    ChartColumn,
    CalendarClock,
    ChevronRight,
    Columns3,
    Download,
    Ellipsis,
    ListChecks,
    Plus,
    Rows3,
    Table2,
    TrendingUp,
    TriangleAlert,
    Upload
  } from '@lucide/svelte';
  import { flip } from 'svelte/animate';
  import { dndzone, type DndEvent } from 'svelte-dnd-action';
  import { refreshAll } from '$app/navigation';
  import { deserialize } from '$app/forms';
  import { holdLockedCard, TOUCH_HOLD_MS } from '#lib/v2/board-drag.js';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageData, PageProps } from './$types';

  type Lane = PageData['lanes'][number];
  type CardEvent = CustomEvent<DndEvent<Lane['rows'][number]>>;

  let { data }: PageProps = $props();

  let importOpen = $state(false);

  const FLIP_MS = 160;

  let deals = $derived(data.deals);
  // With Tasks off the API sends no next step, so the column goes too.
  let tasksOn = $derived(isOn(data.modules, 'tasks'));
  let totals = $derived(data.totals);
  let view = $derived(data.view);

  /* Lanes are built server-side from `/opportunities/kanban/`, which returns
     every stage with its true count. They used to be grouped on the client
     from whatever the list happened to return: correct only until the first
     page boundary, and wrong in the way that looks right: all the columns
     render, each is just short. */
  let lanes = $derived(data.lanes);

  /* Each deal's meter steps through its OWN pipeline's open stages; the list
     can hold deals from several pipelines at once. */
  let openSteps = $derived(
    Object.fromEntries(data.pipelines.map((p) => [p.id, p.stages.filter((s) => s.kind === 'open')]))
  );

  /* The Stage filter offers the chosen pipeline's stages, or every code in
     the org when the list spans all of them (one entry per code, since a
     pipeline created from the defaults repeats them). */
  let stagePool = $derived(
    data.pipelineId ? data.pipelines.filter((p) => p.id === data.pipelineId) : data.pipelines
  );
  let stageOptions = $derived.by(() => {
    const byCode: Record<string, string> = {};
    for (const p of stagePool) {
      for (const s of p.stages) byCode[s.code] ??= s.label;
    }
    return Object.entries(byCode).map(([id, name]) => ({ id, name }));
  });

  const bulk = new BulkSelection(
    () => deals,
    () => ({ url: `${resolve('api/bulk-ids/deals')}${page.url.search}`, total: totals.count })
  );
  let bulkActions = $derived(
    dealBulkActions(
      { people: data.people, tags: data.tags, teams: data.teams },
      stagePool.flatMap((p) => p.stages)
    )
  );

  /* `dndzone` reorders the array it is handed, so the board renders from a
     local copy. Rebuilt whenever the server sends new lanes, which is what
     makes a rejected move snap back: the action calls `refreshAll()` and
     this effect overwrites the optimistic arrangement with the stored one. */
  let boardLanes: Lane[] = $state([]);
  $effect(() => {
    boardLanes = lanes.map((lane) => ({ ...lane, rows: [...lane.rows] }));
  });

  let moveError = $state('');

  /* The header has to describe the cards under it after an optimistic move,
     not the count the server sent before it. A capped lane keeps the server's
     total, since its own rows are not the whole story either way. */
  function laneCount(lane: Lane) {
    return lane.truncated ? lane.count : lane.rows.length;
  }
  /* Money per currency, never added across: there are no exchange rates.
     Nothing priced reads as zero in the org's own currency. */
  function laneMoney(lane: Lane) {
    return perCurrency(sumByCurrency(lane.rows));
  }
  function perCurrency(list: { currency: string; amount: number }[]) {
    return moneyEach(list) || money(0, data.org.currency);
  }

  function onConsider(lane: Lane, e: CardEvent) {
    lane.rows = e.detail.items;
  }

  async function onFinalize(lane: Lane, e: CardEvent) {
    lane.rows = e.detail.items;
    const movedId = e.detail.info?.id;
    const index = e.detail.items.findIndex((r) => r.id === movedId);
    // Finalize fires on both lanes of a cross-lane move. Only the lane now
    // holding the card knows where it landed, so only that one persists.
    if (index === -1) return;
    await persistMove(
      movedId,
      lane.stage,
      e.detail.items[index - 1]?.id,
      e.detail.items[index + 1]?.id
    );
  }

  /**
   * Both neighbours are sent when they exist. The server resolves them inside
   * the destination column and ignores any it cannot find there, so a board
   * another user has rearranged since this one loaded degrades to an append
   * rather than to a position computed from a card that has moved on.
   */
  /** A moved card shows the steps of the stage it landed in, from the move's answer. */
  function setCardSteps(id: string, steps: CardSteps | null) {
    for (const lane of boardLanes) {
      const card = lane.rows.find((row) => row.id === id);
      if (card) card.steps = steps;
    }
  }

  async function persistMove(
    id: string,
    columnId: string,
    aboveId: string | undefined,
    belowId: string | undefined
  ) {
    const body = new FormData();
    body.set('id', id);
    body.set('column_id', columnId);
    if (aboveId) body.set('above_id', aboveId);
    if (belowId) body.set('below_id', belowId);
    try {
      const res = await fetch('?/move', { method: 'POST', body });
      const result = deserialize(await res.text());
      if (result.type === 'success') {
        moveError = '';
        const steps = result.data?.steps;
        if (isCardSteps(steps)) setCardSteps(id, steps);
        return;
      }
      const refusal = result.type === 'failure' ? result.data?.error : undefined;
      moveError = (typeof refusal === 'string' && refusal) || 'Could not move the deal; reverted.';
    } catch {
      moveError = 'Could not move the deal, reverted.';
    }
    await refreshAll();
  }

  /**
   * Whether the current view is actually narrowed, as opposed to merely
   * carrying a query string. `page.url.search` alone is the wrong test: on
   * this page `?view=board` is a layout toggle, not a filter, so a bare
   * "Board" click from the unfiltered list would otherwise claim these
   * numbers are filtered when nothing was. `'all'` is pipeline's own
   * empty-params preset (see `#lib/v2/filters.js`), its declared default, so
   * being on any other preset counts as filtered even when that preset
   * (`open`, `stalled`) sets no field a chip would represent.
   */
  let isFiltered = $derived(
    activeChips('pipeline', page.url, { people: data.people, tags: data.tags }).length > 0 ||
      activePresetKey('pipeline', page.url, data.meId) !== 'all'
  );

  /**
   * Leaving the board keeps every param: the list can run everything the
   * board could and more. Going to the board keeps
   * `view=board` plus only the params the board offers
   * (`data.boardFields`, always returned by `load` regardless of the current
   * view, see the note in `+page.server.ts`); the rest are deliberately
   * dropped, and it is visible rather than silent, since the chips for them
   * disappear along with the params.
   */
  let boardHref = $derived.by(() => {
    const next = new SvelteURLSearchParams();
    next.set('view', 'board');
    // `search` mirrors what `+page.server.ts` forwards to the board itself
    // (the kanban endpoint runs the deal list's filters, `search` among
    // them); it is not one of `boardFields`
    // because it is not a descriptor field, just like on the list view.
    for (const key of [...(data.boardFields ?? []), 'search', 'pipeline']) {
      const value = page.url.searchParams.get(key);
      if (value) next.set(key, value);
    }
    return `/pipeline?${next}`;
  });

  type Deal = PageData['deals'][number];
  let stages = $derived(
    view === 'stages'
      ? stageGroups(
          deals,
          stagePool.flatMap((p) => p.stages).map((s) => s.code)
        )
      : []
  );
  let allClosed = $derived(deals.every((d) => d.stage_kind !== 'open'));

  $effect(() =>
    rememberQueue(
      {
        label: 'Pipeline',
        back: page.url.pathname + page.url.search,
        hrefs: (data.view === 'stages' ? stages.flatMap((s) => s.rows) : deals).map(
          (row) => `/pipeline/${row.id}`
        )
      },
      sessionStorage
    )
  );
</script>

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    Showing <span class="v2-num">{deals.length}</span> of
    <span class="v2-num">{count(totals.count)}</span>
  </p>
{/snippet}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={view}
    views={[
      {
        key: 'stages',
        label: 'Stages',
        icon: Rows3,
        href: withParams(page.url, { view: 'stages' })
      },
      { key: 'board', label: 'Board', icon: Columns3, href: boardHref },
      { key: 'table', label: 'Table', icon: Table2, href: withParams(page.url, { view: 'table' }) }
    ]}
  />
{/snippet}

{#snippet nextStep(d: Deal, step: { text: string; late: boolean })}
  {#if d.next_activity === null}
    <a
      class="v2-next-step late plan"
      href={resolve(asInternalPath(`/pipeline/${d.id}#next-steps`))}
      aria-label="{step.text}: plan one for {d.name}"
    >
      <CalendarClock size={12} style="flex:none" aria-hidden="true" />
      <span>{step.text}</span>
    </a>
  {:else}
    <span class="v2-next-step" class:late={step.late}>
      <CalendarClock size={12} style="flex:none" aria-hidden="true" />
      <span>{step.text}</span>
    </span>
  {/if}
{/snippet}
{#snippet pick(d: Deal)}
  <label class="v2-pick">
    <input
      type="checkbox"
      aria-label={`Select ${d.name}`}
      checked={bulk.has(d.id)}
      onchange={() => bulk.toggle(d.id)}
    />
  </label>
{/snippet}

<PageHeader title="Pipeline">
  {#snippet sub()}
    <!-- Totals come from the API aggregate, never from the rows on screen.
         Not "open deals": the default view is now the pipeline's own "All
         deals" preset (empty params), which includes closed stages, so a word
         that was only ever true under the old hardcoded ?open=true would lie
         here as soon as somebody switched presets. -->
    <span class="v2-num">{count(totals.count)}</span>
    {plural(totals.count, 'deal', 'deals')} ·
    <span class="v2-num">{perCurrency(totals.amount_by_currency)}</span> ·
    <span class="v2-num">{perCurrency(totals.weighted_by_currency)}</span> weighted ·
    <span class="v2-num" style="color:var(--v2-rust)">{totals.stalled_count}</span> stalled
  {/snippet}
  {#snippet actions()}
    <ActionMenu label="More" icon={Ellipsis}>
      <li><button type="button" onclick={() => (importOpen = true)}><Upload />Import</button></li>
      <li><a href={resolve('pipeline/forecast')}><TrendingUp />Forecast</a></li>
      <!-- The page's own query string: the export rebuilds the same API query
           from it, so the file holds every row this list would page through. -->
      <li>
        <a href="{resolve('api/deals/export')}?{page.url.searchParams}" data-sveltekit-reload>
          <Download />Export
        </a>
      </li>
      <li>
        <a
          href={resolve(
            asInternalPath(
              makeReportHref('opportunities', page.url.searchParams, {
                only: view === 'board' ? [...(data.onlyFields ?? []), 'search'] : undefined,
                extra: view === 'board' ? { open: 'true', pipeline: data.pipelineId } : {}
              })
            )
          )}
        >
          <ChartColumn />Make a report
        </a>
      </li>
    </ActionMenu>
    <a class="v2-btn v2-btn-primary" href={resolve('pipeline/new')}><Plus />New deal</a>
  {/snippet}
</PageHeader>

{#if isFiltered}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-xs);margin:8px 0 0">
    These numbers describe the filtered pipeline.
  </p>
{/if}

<div class="v2-pad" style="flex:none">
  <PipelineSwitcher
    url={page.url}
    pipelines={data.pipelines}
    current={data.pipelineId}
    allLabel={view === 'board' ? null : 'All pipelines'}
  />
</div>

{#if bulk.banner}
  <p class="v2-sub v2-pad" role="status" style="font-size:var(--v2-text-sm);margin:8px 0 0">
    {bulk.banner}
  </p>
{/if}
{#if bulk.ids.length > 0}
  <BulkActionBar {bulk} actions={bulkActions} />
{/if}

<LeadImportDrawer bind:open={importOpen} entity="deals" singular="deal" plural="deals" />

<FilterBar
  page="pipeline"
  url={page.url}
  people={data.people}
  tags={data.tags}
  stages={stageOptions}
  sources={sourceFilterOptions(data.sources)}
  meId={data.meId}
  saved={data.savedViews}
  onlyFields={data.onlyFields}
  onlyPresets={data.onlyPresets}
  meta={view === 'board' ? 'Open stages only. Drag a card to change its stage' : 'Sorted by value'}
  trailing={layoutSwitch}
/>

{#if moveError}
  <!-- The card has already snapped back by the time this renders, so the
       message explains a reversal the user has just watched rather than
       warning about one to come. Same banner as the tasks board. -->
  <div class="v2-pad" style="padding-top:12px;flex:none">
    <div class="v2-move-error" role="status">
      <TriangleAlert size={13} style="flex:none" />
      <span>{moveError}</span>
    </div>
  </div>
{/if}

{#if view === 'board'}
  <div class="v2-board">
    {#each boardLanes as lane (lane.stage)}
      <section class="v2-lane">
        <div class="v2-lane-head">
          <span class="v2-label">{lane.label}</span>
          <span class="v2-num">{count(laneCount(lane))} · {laneMoney(lane)}</span>
        </div>
        {#if lane.truncated}
          <!-- The API caps a column at 100 cards. Saying so beats a lane that
               silently stops. Outside the dndzone below, so it never becomes a
               drop target of its own. -->
          <p class="v2-sub" style="padding:0 2px 6px;font-size:var(--v2-text-xs)">
            Showing the first <span class="v2-num">{lane.rows.length}</span>. Filter to see the
            rest.
          </p>
        {/if}
        <div
          class="v2-lane-body"
          use:dndzone={{
            items: lane.rows,
            flipDurationMs: FLIP_MS,
            delayTouchStart: TOUCH_HOLD_MS
          }}
          onconsider={(e: CardEvent) => onConsider(lane, e)}
          onfinalize={(e: CardEvent) => onFinalize(lane, e)}
          onmousedowncapture={holdLockedCard}
          ontouchstartcapture={holdLockedCard}
          onkeydowncapture={holdLockedCard}
        >
          {#each lane.rows as d (d.id)}
            {@const step = dealNextStep(d, tasksOn)}
            <!-- A div, not an anchor: dragging a link fights the browser's own
                 link-drag, so the card is the drag handle and the name inside
                 it is the way in. Matches the tasks board. `data-locked` marks
                 a deal this viewer may not move; the zone's capture handlers
                 keep it from being picked up. -->
            <div
              class="v2-deal-card v2-card-drag"
              data-locked={d.canMove ? undefined : ''}
              animate:flip={{ duration: FLIP_MS }}
            >
              <a
                href={resolve(`pipeline/${d.id}`)}
                style="font-weight:600;letter-spacing:-0.012em;line-height:1.3;color:inherit;text-decoration:none"
              >
                {d.name}
              </a>
              <div class="v2-sub deal-of">
                {d.account.name}{d.closed_on ? ` · closes ${shortDate(d.closed_on)}` : ''}
              </div>
              {#if step}
                <div class="v2-next-step" class:late={step.late}>
                  <CalendarClock size={12} style="flex:none" aria-hidden="true" />
                  <span>{step.text}</span>
                </div>
              {/if}
              {#if d.steps}
                <div class="v2-next-step">
                  <ListChecks size={12} style="flex:none" aria-hidden="true" />
                  <span>{stepsLabel(d.steps)}</span>
                </div>
              {/if}
              <div class="v2-deal-card-foot">
                <span class="v2-num" style="font-weight:640">{money(d.amount, d.currency)}</span>
                <span style="margin-left:auto">
                  <Pill tone={AGING_TONE[d.aging_status]} dot>
                    {AGING_LABEL[d.aging_status] +
                      (d.aging_status === 'green' ? '' : ` · ${d.days_in_current_stage}d`)}
                  </Pill>
                </span>
                <Avatar name={d.assigned_to} size={24} labelled />
              </div>
            </div>
          {:else}
            <p class="v2-sub" style="padding:10px 2px;font-size:var(--v2-text-sm)">
              Nothing in this stage.
            </p>
          {/each}
        </div>
      </section>
    {/each}
  </div>
{:else if deals.length === 0}
  <div class="v2-scroll">
    {#if isFiltered}
      <EmptyState title="No deals match" body="Clear the filters to see every deal you can open.">
        {#snippet icon()}<Columns3 size={21} />{/snippet}
        {#snippet actions()}
          <a class="v2-btn v2-btn-primary" href={resolve('pipeline')}>Clear filters</a>
          <a class="v2-btn" href={resolve('pipeline/new')}>New deal</a>
          <button class="v2-btn" onclick={() => (importOpen = true)}>Import</button>
        {/snippet}
      </EmptyState>
    {:else}
      <EmptyState
        title="No deals yet"
        body={isOn(data.modules, 'leads')
          ? 'A deal is something you hope to sell, with a value and a stage. Add one, or convert a lead that is ready to buy.'
          : 'A deal is something you hope to sell, with a value and a stage. Add your first one here.'}
      >
        {#snippet icon()}<Columns3 size={21} />{/snippet}
        {#snippet actions()}
          <a class="v2-btn v2-btn-primary" href={resolve('pipeline/new')}>New deal</a>
          {#if isOn(data.modules, 'leads')}
            <a class="v2-btn" href={resolve('leads')}>Go to leads</a>
          {/if}
        {/snippet}
      </EmptyState>
    {/if}
  </div>
{:else if view === 'stages'}
  <div class="v2-scroll">
    <div class="stages">
      {#each stages as stage (stage.code)}
        <!-- Won and lost deals start folded: they are history, not work. -->
        <details open={allClosed || stage.rows[0].stage_kind === 'open'}>
          <summary class="v2-group-head">
            <ChevronRight size={14} aria-hidden="true" />
            <h2>{stage.label}</h2>
            <span class="v2-num">
              {stage.rows.length}
              {plural(stage.rows.length, 'deal', 'deals')}{deals.length < (totals.count ?? 0)
                ? ' shown'
                : ''}
            </span>
            <span class="v2-num">{perCurrency(sumByCurrency(stage.rows))}</span>
          </summary>
          <ul class="v2-lines">
            {#each stage.rows as d (d.id)}
              {@const step = d.stage_kind === 'open' ? dealNextStep(d, tasksOn) : null}
              <li class="v2-line deal">
                {@render pick(d)}
                <div class="v2-line-body">
                  <a class="v2-line-title" href={resolve(`pipeline/${d.id}`)} title={d.name}>
                    {d.name}
                  </a>
                  <span class="v2-line-meta">{d.account.name}</span>
                </div>
                <span class="step">
                  {#if step}
                    {@render nextStep(d, step)}
                  {/if}
                </span>
                <span class="health">
                  {#if d.stage_kind === 'open'}
                    <Pill tone={AGING_TONE[d.aging_status]} dot>
                      {AGING_LABEL[d.aging_status]} · {d.days_in_current_stage}d
                    </Pill>
                  {/if}
                </span>
                <span class="closing v2-line-end">{shortDate(d.closed_on)}</span>
                <span class="who"><Avatar name={d.assigned_to} size={26} labelled /></span>
                <span class="amount v2-num">{money(d.amount, d.currency)}</span>
              </li>
            {/each}
          </ul>
        </details>
      {/each}
    </div>
    {@render footer()}
  </div>
{:else}
  <div class="v2-scroll">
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
            <th>Deal</th>
            <th>Stage</th>
            <th>Health</th>
            {#if tasksOn}<th>Next step</th>{/if}
            <th class="v2-r">Value</th>
            <th>Closing</th>
            <th class="v2-r" data-from="1440">In stage</th>
            <th data-from="1280">Owner</th>
          </tr>
        </thead>
        <tbody>
          {#each deals as d (d.id)}
            {@const step = dealNextStep(d, tasksOn)}
            <tr>
              <td data-m="lead">
                {@render pick(d)}
              </td>
              <td data-m="title">
                <a class="v2-row-link" href={resolve(`pipeline/${d.id}`)}>
                  <div class="v2-table-primary">{d.name}</div>
                  <div class="v2-table-secondary">{d.account.name}</div>
                </a>
              </td>
              <td>
                <StageMeter
                  code={d.stage}
                  name={d.stage_label}
                  kind={d.stage_kind}
                  steps={openSteps[d.pipeline] ?? []}
                />
              </td>
              <td data-m="tag">
                <Pill tone={AGING_TONE[d.aging_status]} dot>{AGING_LABEL[d.aging_status]}</Pill>
              </td>
              {#if tasksOn}
                <td>
                  {#if step}
                    {@render nextStep(d, step)}
                  {/if}
                </td>
              {/if}
              <td class="v2-r v2-num" style="font-weight:600">{money(d.amount, d.currency)}</td>
              <td>{shortDate(d.closed_on)}</td>
              <!-- Hidden on a phone: the Health pill beside the title is computed
                   from this same number, so showing both spends a line to say
                   the same thing twice. -->
              <td
                class="v2-r v2-num"
                data-m="hide"
                data-from="1440"
                style={d.aging_status === 'red'
                  ? 'color:var(--v2-rust);font-weight:600'
                  : 'color:var(--v2-slate)'}
              >
                {d.days_in_current_stage}d
              </td>
              <td data-m="hide" data-from="1280">
                <Avatar name={d.assigned_to} size={26} labelled />
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {@render footer()}
  </div>
{/if}

<style>
  .deal-of {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: var(--v2-text-sm);
  }
  .stages {
    display: grid;
    gap: 10px;
    padding: 2px var(--v2-pad) 12px;
  }
  .stages details {
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-card);
    overflow: hidden;
  }
  .stages summary {
    align-items: center;
    min-height: 34px;
    list-style: none;
    cursor: pointer;
  }
  .stages summary::-webkit-details-marker {
    display: none;
  }
  .stages summary:hover {
    background: var(--v2-fill);
  }
  .stages summary:focus-visible {
    outline-offset: -2px;
  }
  .stages details[open] > summary > :global(svg) {
    transform: rotate(90deg);
  }
  .stages .v2-group-head {
    background: var(--v2-head);
  }
  .deal {
    display: grid;
    grid-template-columns: 24px minmax(0, 1fr) 200px 130px 90px 34px 100px;
    gap: 10px;
    min-height: 38px;
  }
  .deal .v2-line-body {
    display: flex;
    align-items: baseline;
    gap: 8px;
  }
  .deal .v2-line-title {
    flex: 0 1 auto;
  }
  .deal .v2-line-meta {
    flex: 0 100 auto;
    min-width: 0;
  }
  .step {
    min-width: 0;
  }
  .step .v2-next-step {
    margin-top: 0;
  }
  .amount {
    text-align: right;
    font-size: var(--v2-text-md);
    font-weight: 640;
  }
  @media (max-width: 768px) {
    .deal {
      grid-template-columns: 28px minmax(0, 1fr) auto;
      gap: 2px 8px;
      padding-block: 8px;
    }
    .deal .v2-line-body {
      display: block;
    }
    .deal .amount {
      grid-area: 1 / 3;
    }
    .step {
      grid-column: 2 / -1;
    }
    .health,
    .closing,
    .who {
      display: none;
    }
  }
  /* One line on a card and in a row: the title can be anything a person
     typed, so it truncates rather than pushing the card or the row wider at
     390px. `late` is overdue or nothing scheduled, the two that need a hand. */
  .v2-next-step {
    display: flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
    max-width: 100%;
    margin-top: 6px;
    font-size: var(--v2-text-xs);
    color: var(--v2-slate);
  }
  .v2-next-step > span {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .plan {
    min-height: 24px;
    text-decoration: none;
  }
  @media (max-width: 768px), (pointer: coarse) {
    .plan {
      min-height: 44px;
      margin-block: -8px;
    }
  }
  .plan:hover {
    text-decoration: underline;
  }
  .v2-next-step.late {
    color: var(--v2-rust);
  }
  td > .v2-next-step {
    display: inline-flex;
    max-width: clamp(120px, 11vw, 170px);
    margin-top: 0;
  }
</style>

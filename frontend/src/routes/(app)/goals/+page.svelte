<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  /**
   * Quota, read against the calendar.
   *
   * A percentage of target is meaningless on its own: 59% is excellent in week
   * two of a quarter and dire in week eleven. SalesGoal.status already knows
   * this. It compares progress against expected pace and returns on_track /
   * at_risk / behind, but v1 rendered only the raw percentage, so the model's
   * one interesting judgement never reached the screen. Here every bar carries
   * a pace marker showing how far through the period we are, and the gap
   * between fill and marker is the whole story.
   *
   * The elapsed-time figure is computed here from period_start and period_end,
   * which is date arithmetic on two fields already in the payload, not an
   * aggregate. Everything that counts records (progress_value,
   * progress_percent, status) stays server-side.
   */
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { money, moneyEach, count, shortDate, daysSince } from '#lib/v2/format.js';
  import {
    GOAL_TYPE_LABEL,
    GOAL_STATUS_LABEL,
    GOAL_STATUS_TONE,
    PERIOD_TYPE_LABEL
  } from '#lib/v2/enums.js';
  import { ChevronRight, Gauge, History, Pencil, Plus, Table2, Target } from '@lucide/svelte';
  import type { PageData, PageProps } from './$types';

  let { data }: PageProps = $props();

  let totals = $derived(data.totals);

  /**
   * The filter bar submits as a plain GET form, so the state lives in the URL:
   * a filtered view is linkable, survives a reload, and re-runs the server load
   * that applies it. The backend does the filtering (`period_type`, `search`,
   * `current`, `active` on the list endpoint); nothing here narrows an array
   * that was already fetched in full.
   */
  let filters = $derived(data.filters ?? { period_type: '', q: '', window: '' });
  let filtered = $derived(Boolean(filters.period_type || filters.q || filters.window));

  type Goal = {
    period_start: string;
    period_end: string;
    progress_percent: number;
    status: string;
    type_weights?: Record<string, number>;
  };

  /** How many deal types this goal re-weighs, for the badge on its card. */
  const weightedTypes = (g: Goal) =>
    Object.entries(g.type_weights ?? {}).filter(([, w]) => Number(w) !== 1).length;

  /** How far through the period we are, 0-100. */
  function elapsedPercent(g: Goal) {
    const start = new Date(g.period_start).getTime();
    const end = new Date(g.period_end).getTime();
    if (!(end > start)) return 100;
    return Math.min(100, Math.max(0, Math.round(((Date.now() - start) / (end - start)) * 100)));
  }

  const isOver = (g: Goal) => (daysSince(g.period_end) ?? -1) > 0;

  let running = $derived(data.goals.filter((g) => !isOver(g)));
  let finished = $derived(data.goals.filter(isOver));

  const owner = (g: { assigned_to?: { name: string } | null; team?: { name: string } | null }) =>
    g.assigned_to?.name ?? (g.team ? `${g.team.name} (team)` : 'Whole org');

  /**
   * SalesGoal.status has no terminal "missed": once period_end passes,
   * expected_pace is pinned at 100, so a goal that ended weeks short keeps
   * reporting "behind" as though you could still do something about it. A
   * finished period is reported as met or missed instead.
   */
  const statusLabel = (g: Goal) =>
    isOver(g) ? (g.progress_percent >= 100 ? 'Target met' : 'Missed') : GOAL_STATUS_LABEL[g.status];

  const statusTone = (g: Goal) =>
    isOver(g) ? (g.progress_percent >= 100 ? 'moss' : 'slate') : GOAL_STATUS_TONE[g.status];

  const barColor = (g: Goal) => {
    const tone = statusTone(g);
    return tone === 'moss'
      ? 'var(--v2-moss)'
      : tone === 'rust'
        ? 'var(--v2-rust)'
        : tone === 'clay'
          ? 'var(--v2-clay)'
          : 'var(--v2-slate)';
  };

  /**
   * Revenue goals are money in the goal's own currency (only won deals in that
   * currency count toward it); deals and activities goals are plain counts.
   * Takes anything with `goal_type` and `currency`, so the leaderboard rows use
   * it too: the board ranks every type together.
   */
  const value = (g: { goal_type: string; currency?: string | null }, n: number) =>
    g.goal_type === 'REVENUE' ? money(n, g.currency || data.org.currency) : count(n);

  /** A per-currency total, or a dash when no revenue goal is active. */
  const moneyTotal = (list: { currency: string; amount: number }[]) => moneyEach(list) || '—';
</script>

<PageHeader title="Goals">
  {#snippet sub()}
    {#if totals.revenue}
      <span class="v2-num">{moneyTotal(totals.achieved)}</span> of
      <span class="v2-num">{moneyTotal(totals.target)}</span> booked,
    {/if}
    <span class="v2-num">{count(totals.active)}</span> active goals
    {#if data.view === 'pace' && totals.behind}
      · <span class="v2-num">{count(totals.behind)}</span> behind pace
    {/if}
  {/snippet}
  {#snippet actions()}
    <a class="v2-btn" href={resolve('goals/history')}><History />History</a>
    {#if data.can_edit}
      <a class="v2-btn v2-btn-primary" href={resolve('goals/new')}><Plus />New goal</a>
    {/if}
  {/snippet}
</PageHeader>

{#snippet bar(g: Goal)}
  <!-- Fill is attainment; the hairline is where the calendar says it should be. -->
  <div class="v2-bar">
    <i style="width:{g.progress_percent}%;background:{barColor(g)}"></i>
    {#if !isOver(g)}
      <span
        class="v2-bar-pace"
        style="left:calc({elapsedPercent(g)}% - 1px)"
        title="{elapsedPercent(g)}% through the period"
      ></span>
    {/if}
  </div>
{/snippet}

{#snippet edit(g: { id: string; name: string })}
  {#if data.can_edit}
    <a
      href={resolve(`goals/${g.id}/edit`)}
      class="v2-btn v2-btn-sm mark"
      aria-label="Edit {g.name}"
      title="Edit {g.name}"
    >
      <Pencil />
    </a>
  {/if}
{/snippet}

{#snippet tiles(goals: PageData['goals'])}
  <ul class="v2-tiles goals">
    {#each goals as g (g.id)}
      <li class="v2-tile" class:v2-off={!g.is_active}>
        <div class="v2-tile-head">
          <div class="v2-line-body">
            <span class="v2-line-title" title={g.name}>{g.name}</span>
            <span class="v2-line-meta">{owner(g)} · {GOAL_TYPE_LABEL[g.goal_type]}</span>
          </div>
          <Pill tone={statusTone(g)}>{statusLabel(g)}</Pill>
        </div>
        <div class="reached">
          <b class="v2-num">{value(g, g.progress_value)}</b>
          <span class="v2-num">of {value(g, g.target_value)}</span>
          <!-- The server's own percentage: it floors and caps at 100, so one
               worked out here would disagree with it. -->
          <b class="v2-num" style="color:{barColor(g)}">{g.progress_percent}%</b>
        </div>
        {@render bar(g)}
        <div class="v2-tile-foot">
          <span class="when">
            {#if isOver(g)}
              Ended {shortDate(g.period_end)}
            {:else}
              Ends {shortDate(g.period_end)} ·
              <span class="v2-num">{elapsedPercent(g)}%</span> of the time gone
            {/if}
            {#if weightedTypes(g)}
              <!-- Progress does not add up to the deals behind it, so say so. -->
              ·
              <span title="Some deal types count at an adjusted value">
                weighted ({weightedTypes(g)})
              </span>
            {/if}
          </span>
          {@render edit(g)}
        </div>
      </li>
    {/each}
  </ul>
{/snippet}

<div class="v2-pad" style="padding-top:12px;flex:none">
  {#if data.view === 'table'}
    <div class="v2-stats">
      <!-- Money only, so revenue goals only, one figure per currency: a deals
         target is not an amount, and there are no exchange rates. -->
      <StatCard
        label="Committed"
        value={moneyTotal(totals.target)}
        tone="ink"
        detail="Active revenue goals"
      />
      <StatCard
        label="Booked"
        value={moneyTotal(totals.achieved)}
        tone="moss"
        detail="Closed-won in period"
      />
      <StatCard
        label="Behind pace"
        value={count(totals.behind)}
        tone={totals.behind ? 'rust' : 'slate'}
        detail={totals.behind ? 'Slower than the calendar' : 'Everyone is on pace'}
      />
      <StatCard label="Active goals" value={count(totals.active)} tone="slate" />
    </div>
  {/if}

  <form class="filters" method="GET" data-sveltekit-reset="false" data-sveltekit-replacestate>
    <input
      class="v2-input"
      type="search"
      name="q"
      value={filters.q}
      placeholder="Search goals by name"
      aria-label="Search goals by name"
    />
    <select class="v2-input" name="period_type" aria-label="Filter by period">
      <option value="">Any period</option>
      {#each Object.entries(PERIOD_TYPE_LABEL) as [key, label] (key)}
        <option value={key} selected={filters.period_type === key}>{label}</option>
      {/each}
    </select>
    <select class="v2-input" name="window" aria-label="Filter by window">
      <option value="">All goals</option>
      <option value="current" selected={filters.window === 'current'}>Running today</option>
      <option value="active" selected={filters.window === 'active'}>Not paused</option>
    </select>
    <button class="v2-btn" type="submit">Filter</button>
    {#if filtered}
      <a class="v2-btn" href={resolve('goals')}>Clear</a>
    {/if}
    <div class="layout">
      <ViewSwitch
        url={page.url}
        current={data.view}
        views={[
          { key: 'pace', label: 'Pace', icon: Gauge },
          { key: 'table', label: 'Table', icon: Table2 }
        ]}
      />
    </div>
  </form>
</div>

<div class="v2-scroll">
  {#if data.goals.length === 0}
    <div class="v2-pad">
      <!-- Three messages. The list is narrowed server-side to the goals a
           non-admin may see (their own and their teams'), so "No goals set" is
           a claim about the org that a member may be reading in front of an org
           full of goals that are simply not theirs. And with a filter applied
           neither claim is true: the goals exist, this view just excluded them,
           so saying "no goals set" would send someone off to create a duplicate
           of one they already have. -->
      {#if filtered}
        <EmptyState
          title="No goals match this filter"
          body="Nothing here matches the search and period you picked. Clearing the filter shows everything you can see."
        >
          {#snippet icon()}<Target size={21} />{/snippet}
          {#snippet actions()}
            <a class="v2-btn" href={resolve('goals')}>Clear filter</a>
          {/snippet}
        </EmptyState>
      {:else}
        <EmptyState
          title={data.can_edit ? 'No goals set' : 'Nothing assigned to you'}
          body={data.can_edit
            ? 'A goal is a target and a period. Once one exists, closed-won deals count towards it automatically. Nobody has to update a number.'
            : 'Nothing is assigned to you or your teams. An administrator sets these, and closed-won deals count towards them automatically once one exists.'}
        >
          {#snippet icon()}<Target size={21} />{/snippet}
          {#snippet actions()}
            {#if data.can_edit}
              <a class="v2-btn v2-btn-primary" href={resolve('goals/new')}>New goal</a>
            {/if}
          {/snippet}
        </EmptyState>
      {/if}
    </div>
  {:else if data.view === 'table'}
    <div class="v2-table-wrap">
      <table class="v2-table v2-rows">
        <thead>
          <tr>
            <th>Goal</th>
            <th>For</th>
            <th>Period</th>
            <th>Progress</th>
            <th class="v2-r" data-from="1280">Reached</th>
            <th class="v2-r">Target</th>
            <th>Status</th>
            {#if data.can_edit}<th class="v2-r">Edit</th>{/if}
          </tr>
        </thead>
        <tbody>
          {#each data.goals as g (g.id)}
            <tr class:v2-off={!g.is_active}>
              <td data-m="title">
                <span class="v2-table-primary">{g.name}</span>
                <span class="v2-table-secondary">
                  {GOAL_TYPE_LABEL[g.goal_type]}{weightedTypes(g) ? ' · weighted' : ''}
                </span>
              </td>
              <td data-m="meta" class="v2-wrap">{owner(g)}</td>
              <td data-m="meta">{shortDate(g.period_start)} to {shortDate(g.period_end)}</td>
              <td data-m="bar">
                <div class="progress">
                  {@render bar(g)}
                  <span class="v2-num">{g.progress_percent}%</span>
                </div>
              </td>
              <td class="v2-r v2-num" data-from="1280" style="font-weight:600">
                {value(g, g.progress_value)}
              </td>
              <td class="v2-r v2-num">{value(g, g.target_value)}</td>
              <td data-m="tag"><Pill tone={statusTone(g)}>{statusLabel(g)}</Pill></td>
              {#if data.can_edit}<td class="v2-r">{@render edit(g)}</td>{/if}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {:else}
    {#if running.length}
      {@render tiles(running)}
    {/if}
    {#if data.leaderboard.length}
      <section class="v2-pad board" aria-labelledby="leaderboard">
        <h2 id="leaderboard" class="v2-section">Leaderboard, by share of own target</h2>
        <ol>
          {#each data.leaderboard as row (row.goal_id)}
            <li>
              <span class="v2-num v2-muted">{row.rank}</span>
              <Avatar name={row.user} size={24} />
              <b>{row.user}</b>
              <span class="v2-num v2-muted">
                {value(row, row.achieved)} of {value(row, row.target)}
              </span>
              <!-- Uncapped, unlike progress_percent: 104% is the interesting one. -->
              <b class="v2-num" class:won={row.percent >= 100}>{row.percent}%</b>
            </li>
          {/each}
        </ol>
      </section>
    {/if}
    {#if finished.length}
      <details class="finished" open={!running.length}>
        <summary class="v2-pad">
          <ChevronRight size={14} aria-hidden="true" />
          Finished periods <span class="v2-num v2-muted">{finished.length}</span>
        </summary>
        {@render tiles(finished)}
      </details>
    {/if}
  {/if}
</div>

<style>
  /*
    Phone first: search on a row of its own and the rest two to a row, where a
    four-across bar would squeeze the search box to nothing. It widens into a single row from the
    768px breakpoint v2.css already uses.
  */
  .mark {
    width: 28px;
    padding-inline: 0;
    justify-content: center;
    flex: none;
  }
  .goals {
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr));
  }
  .reached {
    display: flex;
    align-items: baseline;
    gap: 6px;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
  }
  .reached b {
    font-size: 15px;
    font-weight: 650;
    color: var(--v2-ink);
  }
  .reached b:last-child {
    margin-left: auto;
    font-size: var(--v2-text-md);
  }
  .when {
    flex: 1;
    min-width: 0;
  }
  .progress {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 130px;
  }
  .progress :global(.v2-bar) {
    flex: 1;
  }
  .board h2 {
    margin: 4px 0 6px;
  }
  .board ol {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr));
    gap: 0 24px;
    margin: 0 0 12px;
    padding: 0;
    list-style: none;
  }
  .board li {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 34px;
    border-top: 1px solid var(--v2-line);
    font-size: var(--v2-text-md);
  }
  .board li b:last-child {
    margin-left: auto;
  }
  .won {
    color: var(--v2-moss);
  }
  .finished summary {
    display: flex;
    align-items: center;
    gap: 6px;
    min-height: 34px;
    font-size: var(--v2-text-md);
    font-weight: 600;
    list-style: none;
    cursor: pointer;
  }
  .finished summary::-webkit-details-marker {
    display: none;
  }
  .finished summary:focus-visible {
    outline-offset: -2px;
  }
  .finished[open] > summary > :global(svg) {
    transform: rotate(90deg);
  }
  @media (max-width: 768px) {
    .mark {
      width: 44px;
    }
    .finished summary {
      min-height: 44px;
    }
  }
  .filters {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin: 12px 0;
  }

  .filters :global(.v2-btn) {
    min-height: var(--v2-tap);
    justify-content: center;
  }

  .filters :global(.v2-input) {
    min-height: var(--v2-tap);
  }

  .filters input {
    grid-column: 1 / -1;
  }
  .layout {
    justify-self: end;
  }

  @media (min-width: 769px) {
    .filters input {
      grid-column: auto;
    }
    .filters {
      grid-template-columns: minmax(0, 1fr) repeat(5, auto);
      align-items: center;
    }
  }
</style>

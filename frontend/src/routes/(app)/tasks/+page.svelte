<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  /**
   * Tasks are the one list where the row itself is the work, so every row
   * carries the control that finishes it. v1 needed a click into a detail
   * page to tick a checkbox, which is why nobody ticked them.
   *
   * Now on the real API, and the tick is a PATCH. The mock left a note saying
   * this must never become "a tick that looks saved and is not", so the row
   * shows a pending state while the request is in flight and takes whatever
   * the server says, rather than assuming it worked.
   */
  import { page } from '$app/state';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SectionTabs from '#lib/v2/components/SectionTabs.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import BulkActionBar from '#lib/v2/components/BulkActionBar.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { count } from '#lib/v2/format.js';
  import { todayIn } from '#lib/v2/dates.js';
  import { isNarrowed } from '#lib/v2/filters.js';
  import { daysPast, dueText, taskLanes } from '#lib/v2/lanes.js';
  import { taskBulkActions } from '#lib/v2/bulk.js';
  import { BulkSelection } from '#lib/v2/bulk-selection.svelte.js';
  import { TASK_PRIORITY_TONE, TASK_STATUS_TONE } from '#lib/v2/enums.js';
  import { enhance } from '#lib/enhance.js';
  import { CircleCheck, Circle, Columns3, Plus, Table2 } from '@lucide/svelte';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageData, PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let totals = $derived(data.totals);
  let tasks = $derived(data.tasks);

  /** Rows with a save in flight, so the tick can show it is thinking. */
  let saving = $state<Record<string, boolean>>({});

  let today = $derived(todayIn(data.org.timezone));
  let lanes = $derived(data.view === 'planner' ? taskLanes(tasks, today) : []);

  /** Overdue is only meaningful for something still open. */
  const overdueDays = (t: { due_date: string | null; is_done: boolean }) => {
    if (t.is_done) return 0;
    return Math.max(0, daysPast(t.due_date, today) ?? 0);
  };

  const bulk = new BulkSelection(
    () => tasks,
    () => ({
      url: `${resolve('api/bulk-ids/tasks')}${page.url.search}`,
      total: data.showAll ? totals.count : totals.open
    })
  );
  let bulkActions = $derived(
    taskBulkActions({ people: data.people, tags: data.tags, teams: data.teams })
  );

  $effect(() =>
    rememberQueue(
      {
        label: 'Tasks',
        back: page.url.pathname + page.url.search,
        hrefs: (data.view === 'planner' ? lanes.flatMap((l) => l.rows) : tasks).map(
          (row) => `/tasks/${row.id}`
        )
      },
      sessionStorage
    )
  );
</script>

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    Showing <span class="v2-num">{tasks.length}</span> of
    <span class="v2-num">{count(data.showAll ? totals.count : totals.open)}</span>
    {data.showAll ? 'tasks' : 'open'}
    {#if !data.showAll}
      · <a href={resolve('tasks?all=1')} style="color:inherit">include completed</a>
    {:else}
      · <a href={resolve('tasks')} style="color:inherit">open only</a>
    {/if}
  </p>
{/snippet}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={data.view}
    views={[
      { key: 'planner', label: 'Planner', icon: Columns3 },
      { key: 'table', label: 'Table', icon: Table2 }
    ]}
  />
{/snippet}

{#snippet tick(t: PageData['tasks'][number])}
  <form
    method="POST"
    action="?/toggle"
    use:enhance={() => {
      saving[t.id] = true;
      return async ({ update }) => {
        await update({ reset: false });
        saving[t.id] = false;
      };
    }}
  >
    <input type="hidden" name="id" value={t.id} />
    <input type="hidden" name="done" value={t.is_done ? 'false' : 'true'} />
    <button
      type="submit"
      class="v2-tick"
      disabled={saving[t.id]}
      aria-label={t.is_done ? `Reopen ${t.title}` : `Mark ${t.title} done`}
    >
      {#if t.is_done}
        <CircleCheck size={17} style="color:var(--v2-moss)" />
      {:else}
        <Circle size={17} />
      {/if}
    </button>
  </form>
{/snippet}

{#snippet pick(t: PageData['tasks'][number])}
  <label class="v2-pick">
    <input
      type="checkbox"
      aria-label={`Select ${t.title}`}
      checked={bulk.has(t.id)}
      onchange={() => bulk.toggle(t.id)}
    />
  </label>
{/snippet}

<PageHeader title="Tasks">
  {#snippet sub()}
    <span class="v2-num">{count(totals.open)}</span> open ·
    <span class="v2-num" style="color:var(--v2-rust)">{count(totals.overdue)}</span> overdue
  {/snippet}
  {#snippet actions()}
    <a class="v2-btn v2-btn-primary" href={resolve('tasks/new')}><Plus />New task</a>
  {/snippet}
</PageHeader>

{#if isNarrowed(page.url)}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-xs);margin:8px 0 0">
    These numbers describe the filtered list.
  </p>
{/if}

<SectionTabs set="tasks" />

<!-- The planner's columns carry these counts, so only the table needs them above it. -->
{#if data.view === 'table'}
  <div class="v2-pad" style="padding-top:14px;flex:none">
    <div class="v2-stats">
      <StatCard
        label="Overdue"
        value={count(totals.overdue)}
        tone={totals.overdue ? 'rust' : 'slate'}
        detail={totals.overdue ? 'Do these before anything else' : 'Nothing late'}
      />
      <StatCard label="Due this week" value={count(totals.due_this_week)} tone="clay" />
      <StatCard label="Open" value={count(totals.open)} tone="ink" />
      <!-- The mock's fourth card was "Done this week". `Task` has no
         `completed_at`, so nothing records when a task was finished and that
         number could only have been invented. This one is real, and it is the
         more useful of the two: a task with no due date never becomes overdue
         and never appears in "due this week", so nothing ever puts it in front
         of anyone. -->
      <StatCard
        label="No due date"
        value={count(totals.no_due_date)}
        tone={totals.no_due_date ? 'clay' : 'slate'}
        detail={totals.no_due_date ? 'These never come up on their own' : 'Everything is dated'}
      />
    </div>
  </div>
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
  page="tasks"
  url={page.url}
  people={data.people}
  meId={data.meId}
  meta={data.view === 'table' ? 'Newest first' : 'Soonest first'}
  trailing={layoutSwitch}
/>

{#if form?.error}
  <p class="v2-pad v2-form-error" role="alert">{form.error}</p>
{/if}

<div class="v2-scroll">
  {#if tasks.length === 0}
    <EmptyState
      title={data.showAll ? 'No tasks yet' : 'Nothing on your list'}
      body={data.showAll
        ? 'Tasks show up here when you add one, or when a deal, ticket or lead needs a follow-up scheduled.'
        : 'Everything on your list is done. Show completed to see what you finished.'}
    >
      {#snippet icon()}<CircleCheck size={21} />{/snippet}
      {#snippet actions()}
        <a class="v2-btn v2-btn-primary" href={resolve('tasks/new')}>New task</a>
        {#if !data.showAll}
          <a class="v2-btn" href={resolve('tasks?all=1')}>Show completed</a>
        {/if}
      {/snippet}
    </EmptyState>
  {:else if data.view === 'planner'}
    <div class="v2-lanes">
      {#each lanes as lane (lane.key)}
        <section aria-labelledby="lane-{lane.key}" style="--tone:var(--v2-{lane.tone})">
          <div class="v2-group-head">
            <h2 id="lane-{lane.key}">{lane.label}</h2>
            <span class="v2-num">{lane.rows.length}</span>
          </div>
          <ul class="v2-lines">
            {#each lane.rows as t (t.id)}
              <li class="v2-line">
                {@render tick(t)}
                <div class="v2-line-body">
                  <a class="v2-line-title" href={resolve(`tasks/${t.id}`)} title={t.title}>
                    {t.title}
                  </a>
                  <span class="v2-line-meta">
                    {[
                      `${t.priority} priority`,
                      t.related?.name,
                      t.subtasks && `${t.subtasks.done}/${t.subtasks.total} subtasks`,
                      t.assigned_names.map((name) => name.split(' ')[0]).join(', ') || 'Unassigned'
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                </div>
                {#if !t.is_done && t.due_date}
                  <span class="v2-line-end v2-num" class:v2-late={overdueDays(t) > 0}>
                    {dueText(t.due_date, today)}
                  </span>
                {/if}
                {@render pick(t)}
              </li>
            {/each}
          </ul>
        </section>
      {/each}
    </div>
    {@render footer()}
  {:else}
    <div class="v2-table-wrap">
      <table class="v2-table v2-rows">
        <thead>
          <tr>
            <th style="width:38px"><span class="v2-sr-only">Done</span></th>
            <th>Task</th>
            <th>Attached to</th>
            <th>Priority</th>
            <th>Status</th>
            <th data-from="1280">Owner</th>
            <th class="v2-r">Due</th>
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
          </tr>
        </thead>
        <tbody>
          {#each tasks as t (t.id)}
            {@const late = overdueDays(t)}
            <tr class:v2-off={t.is_done}>
              <!-- Not the identifier, so it must not take the title slot, but it
                   is the one control on this row, so it stays on the title line
                   at the left rather than dropping into the meta run. -->
              <td data-m="lead">
                {@render tick(t)}
              </td>
              <td data-m="title" class="task-title">
                <a
                  href={resolve(`tasks/${t.id}`)}
                  class="v2-table-primary"
                  style={t.is_done ? 'text-decoration:line-through' : ''}
                >
                  {t.title}
                </a>
                {#if t.parent}
                  <span class="v2-table-secondary v2-task-part">Part of {t.parent.title}</span>
                {/if}
                {#if t.subtasks}
                  <span class="v2-table-secondary v2-task-part">
                    {t.subtasks.done} of {t.subtasks.total} subtasks done
                  </span>
                {/if}
                {#if t.description}
                  <span class="v2-table-secondary v2-task-note">{t.description}</span>
                {/if}
              </td>
              <td>
                {#if t.related}
                  <a href={resolve(asInternalPath(t.related.href))} style="color:inherit">
                    {t.related.name}
                  </a>
                  <span class="v2-table-secondary v2-task-kind" data-from="1280">
                    {t.related.kind}
                  </span>
                {:else}
                  <span class="v2-muted">—</span>
                {/if}
              </td>
              <td><Pill tone={TASK_PRIORITY_TONE[t.priority]}>{t.priority}</Pill></td>
              <td data-m="tag">
                <Pill tone={TASK_STATUS_TONE[t.status]}>{t.status}</Pill>
              </td>
              <td data-m="hide" data-from="1280">
                {#if t.assigned_names.length}
                  <span style="display:flex;gap:5px;align-items:center">
                    {#each t.assigned_names as person (person)}
                      <Avatar name={person} size={26} labelled />
                    {/each}
                  </span>
                {:else}
                  <span class="v2-muted">nobody</span>
                {/if}
              </td>
              <td
                class="v2-r"
                class:v2-muted={!late}
                style={late ? 'color:var(--v2-rust);font-weight:600' : ''}
              >
                {t.is_done && t.due_date ? '—' : dueText(t.due_date, today)}
              </td>
              <td class="task-pick">
                {@render pick(t)}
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
  .task-title {
    white-space: normal;
    max-width: 420px;
  }
  @media (min-width: 769px) {
    .task-title {
      min-width: 200px;
      padding-block: 5px;
    }
  }
  .v2-task-note,
  .v2-task-part {
    display: block;
  }
  .v2-task-kind {
    margin-left: 6px;
  }
  .v2-tick {
    border: 0;
    background: none;
    padding: 0;
    min-width: 28px;
    min-height: 28px;
    margin: 0 -5px;
    display: grid;
    place-items: center;
    cursor: pointer;
    color: var(--v2-slate);
  }
  .v2-tick:hover {
    color: var(--v2-ink);
  }
  .v2-tick:disabled {
    cursor: progress;
    opacity: 0.45;
  }
  /* Checking a task off is the main reason this page gets opened on a phone,
     and the target was the 17px icon itself. Grown to 40px and pulled back by
     the overhang, so the target changes but the layout does not. */
  @media (max-width: 768px) {
    /* The left gutter is the tick's, so the picker takes the free corner. */
    .v2-table td.task-pick {
      position: absolute;
      right: 14px;
      bottom: 8px;
      margin: 0;
    }
    .v2-tick {
      min-width: 40px;
      min-height: 40px;
      margin: -9px 0 -9px -11px;
    }
    /* A note long enough to explain itself is long enough to bury the next
       three tasks. Two lines here, the rest on the task itself. */
    .v2-task-note {
      display: -webkit-box;
      -webkit-line-clamp: 2;
      line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    /* Hidden here rather than with data-m="hide", which would tie at equal
       specificity with the rule above and resolve on stylesheet order. */
    .v2-task-kind {
      display: none;
    }
  }
</style>

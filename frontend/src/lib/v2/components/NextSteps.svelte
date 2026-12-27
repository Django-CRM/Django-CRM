<script lang="ts">
  import { tick } from 'svelte';
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { addDays, todayIn } from '#lib/v2/dates.js';
  import { daysPast, dueText } from '#lib/v2/lanes.js';
  import { CalendarClock, Plus } from '@lucide/svelte';

  /**
   * What is planned on this record, above its history. With nothing planned the
   * form is already open: a record with no next step is the one that goes quiet.
   */
  let {
    tasks,
    timeZone,
    error = null
  }: {
    tasks:
      { id: string; title: string; due_date: string | null; assigned_names: string[] }[] | null;
    timeZone: string;
    error?: string | null;
  } = $props();

  let today = $derived(todayIn(timeZone));
  let adding = $state(false);
  let busy = $state(false);
  let heading: HTMLElement | undefined = $state();
  let title: HTMLInputElement | undefined = $state();

  async function showForm(open: boolean) {
    adding = open;
    await tick();
    (open ? title : heading)?.focus();
  }
</script>

<section class="v2-card steps" id="next-steps" aria-labelledby="next-steps-title">
  <div class="v2-group-head">
    <CalendarClock size={14} aria-hidden="true" />
    <h2 id="next-steps-title" tabindex="-1" bind:this={heading}>Next steps</h2>
    {#if tasks?.length}
      <span class="v2-num">{tasks.length}</span>
      {#if !adding}
        <button type="button" class="v2-btn v2-btn-sm" onclick={() => showForm(true)}>
          <Plus />Add
        </button>
      {/if}
    {/if}
  </div>

  {#if tasks === null}
    <p class="v2-sub none">The tasks on this record could not be loaded.</p>
  {:else}
    <ul class="v2-lines">
      {#each tasks as task (task.id)}
        {@const late = (daysPast(task.due_date, today) ?? 0) > 0}
        <li class="v2-line">
          <form
            method="POST"
            action="?/finishTask"
            use:enhance={() =>
              async ({ update }) => {
                await update();
                heading?.focus();
              }}
          >
            <input type="hidden" name="task" value={task.id} />
            <button class="tick" aria-label="Mark {task.title} done" title="Mark done">
              <span></span>
            </button>
          </form>
          <a class="v2-line-title v2-line-body" href={resolve(`tasks/${task.id}`)}>{task.title}</a>
          <span class="v2-line-end">{task.assigned_names.join(', ')}</span>
          <span class="v2-line-end" class:v2-late={late}>{dueText(task.due_date, today)}</span>
        </li>
      {/each}
    </ul>
    {#if adding || tasks.length === 0}
      <form
        method="POST"
        action="?/addTask"
        class="add"
        use:enhance={() => {
          busy = true;
          return async ({ result, update }) => {
            await update({ reset: result.type === 'success' });
            busy = false;
            if (result.type === 'success') await showForm(false);
          };
        }}
      >
        <input
          class="v2-input"
          name="title"
          bind:this={title}
          required
          maxlength="200"
          placeholder="Nothing planned yet? Add a call, an email, a meeting…"
          aria-label="Next step"
        />
        <input
          class="v2-input"
          type="date"
          name="due_date"
          value={addDays(today, 1)}
          aria-label="Due date"
        />
        <button class="v2-btn" disabled={busy}>{busy ? 'Adding…' : 'Add'}</button>
        {#if tasks.length}
          <button type="button" class="v2-btn" onclick={() => showForm(false)}>Cancel</button>
        {/if}
      </form>
    {/if}
  {/if}
  {#if error}<p class="v2-error none" role="alert">{error}</p>{/if}
</section>

<style>
  .steps {
    margin-bottom: 14px;
  }
  .v2-group-head {
    align-items: center;
    min-height: 34px;
  }
  .v2-group-head .v2-btn {
    margin-left: auto;
  }
  .none {
    margin: 0;
    padding: 0 10px 10px;
    font-size: var(--v2-text-sm);
  }
  .tick {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    margin-left: -5px;
    padding: 0;
    border: 0;
    background: none;
    cursor: pointer;
  }
  .tick span {
    width: 16px;
    height: 16px;
    border: 1.5px solid var(--v2-control);
    border-radius: 50%;
  }
  .tick:hover span {
    border-color: var(--v2-moss);
    background: var(--v2-moss);
  }
  a.v2-line-title:hover {
    text-decoration: underline;
  }
  .add {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding: 4px 10px 10px;
  }
  .add [name='title'] {
    flex: 1 1 220px;
    min-width: 0;
  }
  .add [name='due_date'] {
    flex: 0 1 150px;
  }
  @media (max-width: 768px) {
    .tick {
      width: 44px;
      height: 44px;
      margin-left: -12px;
    }
    .add [name='due_date'] {
      flex: 1;
    }
  }
</style>

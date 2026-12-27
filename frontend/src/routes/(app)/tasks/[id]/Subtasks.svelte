<script lang="ts">
  /** A main task's subtasks: tick them off, open them, or add one. */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { daysSince, relativeDays } from '#lib/v2/format.js';
  import { Circle, CircleCheck } from '@lucide/svelte';
  import type { PageData } from './$types';

  type Draft = { title: string; due_date: string | null; assigned_to: string[] };

  let {
    subtasks,
    owners,
    refused
  }: {
    subtasks: PageData['subtasks'];
    owners: PageData['owners'];
    refused?: { error: string; values: Draft };
  } = $props();

  let done = $derived(subtasks.filter((t) => t.is_done).length);
  let busy = $state(false);

  const late = (t: PageData['subtasks'][number]) =>
    !t.is_done && t.due_date !== null && (daysSince(t.due_date) ?? 0) > 0;
</script>

<section class="subtasks" aria-label="Subtasks">
  <div class="v2-label">
    Subtasks
    {#if subtasks.length}
      <span class="v2-num">{done} of {subtasks.length} done</span>
    {/if}
  </div>

  {#if subtasks.length}
    <ul class="v2-card">
      {#each subtasks as t (t.id)}
        <li>
          <form method="POST" action="?/toggleSubtask" use:enhance>
            <input type="hidden" name="id" value={t.id} />
            <input type="hidden" name="done" value={t.is_done ? 'false' : 'true'} />
            <button
              class="tick"
              class:is-done={t.is_done}
              aria-label={t.is_done ? `Reopen ${t.title}` : `Mark ${t.title} done`}
            >
              {#if t.is_done}<CircleCheck size={18} />{:else}<Circle size={18} />{/if}
            </button>
          </form>
          <a href={resolve(`tasks/${t.id}`)} class:is-done={t.is_done}>
            <span class="title">{t.title}</span>
            <span class="v2-sub" class:late={late(t)}>
              {[
                t.due_date ? `due ${relativeDays(t.due_date)}` : null,
                t.assigned_names.join(', ') || 'nobody assigned'
              ]
                .filter(Boolean)
                .join(' · ')}
            </span>
          </a>
        </li>
      {/each}
    </ul>
  {/if}

  <form
    method="POST"
    action="?/addSubtask"
    class="add"
    use:enhance={() => {
      busy = true;
      return async ({ result, update }) => {
        await update({ reset: result.type === 'success' });
        busy = false;
      };
    }}
  >
    {#if refused}<p class="v2-form-error" role="alert">{refused.error}</p>{/if}
    <input
      class="v2-input name"
      name="title"
      required
      maxlength="200"
      placeholder="Add a subtask"
      aria-label="Subtask name"
      value={refused?.values.title ?? ''}
    />
    <input
      class="v2-input"
      type="date"
      name="due_date"
      aria-label="Subtask due date"
      value={refused?.values.due_date ?? ''}
    />
    <select class="v2-input" name="assigned_to" aria-label="Assign subtask to">
      <option value="">Nobody yet</option>
      {#each owners as person (person.id)}
        <option value={person.id} selected={refused?.values.assigned_to[0] === person.id}>
          {person.name}
        </option>
      {/each}
    </select>
    <button class="v2-btn" disabled={busy}>Add</button>
  </form>
</section>

<style>
  .subtasks {
    max-width: 70ch;
    margin-top: 26px;
  }
  .subtasks .v2-label {
    display: flex;
    gap: 10px;
    margin-bottom: 10px;
  }
  ul {
    list-style: none;
    margin: 0 0 10px;
    padding: 0;
  }
  li {
    display: flex;
    align-items: center;
    padding: 0 12px 0 2px;
  }
  li + li {
    border-top: 1px solid var(--v2-line);
  }
  .tick {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    padding: 0;
    border: 0;
    background: none;
    color: var(--v2-slate);
    cursor: pointer;
  }
  .tick.is-done {
    color: var(--v2-moss);
  }
  li a {
    flex: 1;
    min-width: 0;
    padding: 8px 0;
    color: inherit;
    text-decoration: none;
    font-size: var(--v2-text-md);
  }
  li a:hover .title {
    text-decoration: underline;
  }
  li a.is-done .title {
    color: var(--v2-slate);
    text-decoration: line-through;
  }
  .title {
    display: block;
    overflow-wrap: anywhere;
  }
  li .v2-sub {
    font-size: var(--v2-text-xs);
  }
  li .late {
    color: var(--v2-rust);
    font-weight: 600;
  }
  .add {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .add p {
    flex-basis: 100%;
    margin: 0;
  }
  .add .v2-input {
    flex: 1 1 120px;
    width: auto;
    min-width: 0;
  }
  .add .name {
    flex-basis: 100%;
  }
</style>

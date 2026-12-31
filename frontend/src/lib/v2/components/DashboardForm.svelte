<script lang="ts">
  import { untrack } from 'svelte';
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { enhance } from '#lib/enhance.js';
  import { ArrowDown, ArrowUp, X } from '@lucide/svelte';

  /** A new dashboard and a changed one: a name, reports in order, and who sees it. */
  type Values = { name: string; is_shared: boolean; reports: string[] };
  let {
    reports,
    most,
    saved = null,
    result = null,
    cancelHref
  }: {
    reports: { id: string; name: string; is_shared: boolean }[];
    /** How many reports fit. */
    most: number;
    saved?: Values | null;
    result?: { error?: string; values?: Values } | null;
    cancelHref: string;
  } = $props();

  const start = untrack(() => result?.values ?? saved);
  let name = $state(start?.name ?? '');
  let shared = $state(start?.is_shared ?? false);
  let chosen: string[] = $state(start?.reports ?? []);
  let busy = $state(false);

  // One deleted in another tab since the page opened is dropped.
  let rows = $derived(chosen.flatMap((id) => reports.filter((r) => r.id === id)));
  let rest = $derived(reports.filter((r) => !chosen.includes(r.id)));

  function move(from: number, to: number) {
    const ids = rows.map((r) => r.id);
    ids.splice(to, 0, ...ids.splice(from, 1));
    chosen = ids;
  }
  function add(e: Event & { currentTarget: HTMLSelectElement }) {
    if (e.currentTarget.value) chosen = [...rows.map((r) => r.id), e.currentTarget.value];
    e.currentTarget.value = '';
  }
</script>

<div class="v2-scroll">
  <div class="v2-pad">
    <form
      class="v2-form"
      method="POST"
      action="?/save"
      use:enhance={() => {
        busy = true;
        return async ({ update }) => {
          await update({ reset: false });
          busy = false;
        };
      }}
    >
      {#if result?.error}<p class="v2-error" role="alert">{result.error}</p>{/if}
      <div class="v2-field">
        <label for="dashboard-name">Name</label>
        <input
          id="dashboard-name"
          class="v2-input"
          name="name"
          maxlength="100"
          required
          bind:value={name}
        />
      </div>

      <div class="v2-field">
        <label for="add-report">Reports</label>
        {#if rows.length > 0}
          <ol>
            {#each rows as row, i (row.id)}
              <li>
                <input type="hidden" name="report" value={row.id} />
                <span>
                  {row.name}
                  {#if !row.is_shared}<small class="v2-sub">Only you</small>{/if}
                </span>
                <button
                  class="v2-btn v2-btn-quiet"
                  type="button"
                  aria-label="Move {row.name} up"
                  disabled={i === 0}
                  onclick={() => move(i, i - 1)}
                >
                  <ArrowUp />
                </button>
                <button
                  class="v2-btn v2-btn-quiet"
                  type="button"
                  aria-label="Move {row.name} down"
                  disabled={i === rows.length - 1}
                  onclick={() => move(i, i + 1)}
                >
                  <ArrowDown />
                </button>
                <button
                  class="v2-btn v2-btn-quiet"
                  type="button"
                  aria-label="Remove {row.name}"
                  onclick={() => (chosen = chosen.filter((id) => id !== row.id))}
                >
                  <X />
                </button>
              </li>
            {/each}
          </ol>
        {/if}
        <select
          id="add-report"
          class="v2-input"
          disabled={rest.length === 0 || rows.length >= most}
          onchange={add}
        >
          <option value="">
            {rows.length >= most
              ? `A dashboard holds ${most} reports`
              : rest.length === 0
                ? 'Every report is on it'
                : 'Add a report'}
          </option>
          {#each rest as r (r.id)}
            <option value={r.id}>{r.name}{r.is_shared ? '' : ' (only you)'}</option>
          {/each}
        </select>
      </div>

      <div class="v2-field">
        <label class="tick">
          <input type="checkbox" name="is_shared" value="true" bind:checked={shared} />
          Share with everyone in the organization
        </label>
        <p class="v2-hint">
          {shared
            ? 'Anyone can open it, and each person sees figures for the records they can see. Every report on it has to be shared too.'
            : 'Only you can see it.'}
        </p>
      </div>
      <div class="buttons">
        <button class="v2-btn v2-btn-primary" type="submit" disabled={busy || rows.length === 0}>
          {busy ? 'Saving…' : 'Save dashboard'}
        </button>
        <a class="v2-btn" href={resolve(asInternalPath(cancelHref))}>Cancel</a>
      </div>
    </form>
  </div>
</div>

<style>
  form {
    margin-inline: 0;
    padding-top: 14px;
  }
  ol {
    margin: 0 0 8px;
    padding: 0;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-card);
    list-style: none;
  }
  li {
    display: flex;
    align-items: center;
    gap: 2px;
    padding: 4px 4px 4px 12px;
  }
  li + li {
    border-top: 1px solid var(--v2-line);
  }
  li span {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  li small {
    display: block;
  }
  li button {
    min-width: var(--v2-tap);
    min-height: var(--v2-tap);
    justify-content: center;
    padding-inline: 0;
  }
  .tick {
    display: flex;
    min-height: var(--v2-tap);
    align-items: center;
    gap: 8px;
    font-weight: 400;
  }
  .buttons {
    display: flex;
    gap: 8px;
  }
</style>

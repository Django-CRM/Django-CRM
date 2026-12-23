<script lang="ts">
  import { applyAction, deserialize } from '$app/forms';
  import { refreshAll } from '$app/navigation';
  import { sendInBatches, type BulkAnswer } from '#lib/v2/bulk-batches.js';
  import type { BulkAction } from '#lib/v2/bulk.js';
  import type { BulkSelection } from '#lib/v2/bulk-selection.svelte.js';
  import { count } from '#lib/v2/format.js';

  let { bulk, actions }: { bulk: BulkSelection; actions: BulkAction[] } = $props();

  let ids = $derived(bulk.ids);
  // The size of the run under way and how far it has got, or null.
  let run = $state<{ total: number; done: number } | null>(null);
  let picking = $state(false);

  // Which action was picked in the menu. '' means the menu is showing.
  let picked = $state('');
  let action = $derived(actions.find((a) => a.key === picked));
  // The single picker's live value, so the date field can appear the moment a
  // closing option is picked. Blank, so Apply cannot fire on an unmade choice.
  let value = $state('');
  // Delete is a two-click confirm. Kept apart from `picked` so leaving
  // through Back does not skip the confirm on the next attempt.
  let armed = $state(false);

  function back() {
    picked = '';
    value = '';
    armed = false;
  }

  async function selectMatching() {
    picking = true;
    await bulk.pickMatching();
    picking = false;
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (run) return;
    const form = event.currentTarget as HTMLFormElement;
    const fields = new FormData(form);
    const url = form.getAttribute('action') ?? '';
    const chosen = [...ids];

    async function send(batch: string[]): Promise<BulkAnswer> {
      const body = new FormData();
      for (const [name, value] of fields) body.append(name, value);
      for (const id of batch) body.append('ids', id);
      const response = await fetch(url, { method: 'POST', body });
      const result = deserialize<BulkAnswer, BulkAnswer>(await response.text());
      if (result.type === 'success' || result.type === 'failure') return result.data ?? {};
      // Signed out, most likely: let SvelteKit go where it was told to.
      if (result.type === 'redirect') await applyAction(result);
      return {};
    }

    run = { total: chosen.length, done: 0 };
    const outcome = await sendInBatches(chosen, send, (done) => {
      run = { total: chosen.length, done };
    });
    await refreshAll();
    run = null;
    back();
    bulk.done(outcome);
  }
</script>

<!-- Batches not sent yet are lost with the page, so leaving it asks first. -->
<svelte:window
  onbeforeunload={(event) => {
    if (run && run.total > run.done) event.preventDefault();
  }}
/>

<div class="v2-bulkbar" role="region" aria-label="Bulk actions">
  {#if run}
    <span role="status">
      {picked === 'delete' ? 'Deleting' : 'Updating'}:
      <span class="v2-num">{count(run.done)} of {count(run.total)}</span> done. Keep this page open.
    </span>
  {:else}
    <span class="v2-num">{count(ids.length)} selected</span>
    {#if bulk.more}
      <button type="button" class="v2-btn" disabled={picking} onclick={selectMatching}>
        Select all {count(bulk.more)}
      </button>
    {/if}
    <button type="button" class="v2-btn" onclick={bulk.clear}>Clear</button>
  {/if}

  {#if run}
    <!-- Its progress line is all there is to show. -->
  {:else if picked === 'delete'}
    <form method="POST" action="?/bulkDelete" onsubmit={submit}>
      {#if !armed}
        <button type="button" class="v2-btn" onclick={() => (armed = true)}>
          Delete {count(ids.length)}
        </button>
      {:else}
        <span>Move {count(ids.length)} to the recycle bin?</span>
        <button type="submit" class="v2-btn v2-btn-primary">Confirm</button>
        <button type="button" class="v2-btn" onclick={() => (armed = false)}>Cancel</button>
      {/if}
      <button type="button" class="v2-btn" onclick={back}>Back</button>
    </form>
  {:else if action}
    <form method="POST" action="?/bulkUpdate" onsubmit={submit}>
      <input type="hidden" name="field" value={action.key} />

      {#if action.multiple}
        <select class="v2-input" name="value" aria-label={action.prompt} multiple required>
          {#each action.options as o (o.id)}<option value={o.id}>{o.name}</option>{/each}
        </select>
      {:else}
        <select class="v2-input" name="value" aria-label={action.prompt} bind:value required>
          <option value="">{action.prompt}</option>
          {#each action.options as o (o.id)}<option value={o.id}>{o.name}</option>{/each}
        </select>
        {#if action.dated?.ids.includes(value)}
          <input
            class="v2-input"
            type="date"
            name="closed_on"
            aria-label="Closed on (optional)"
            aria-describedby="bulk-closed-hint"
          />
          <span class="v2-hint" id="bulk-closed-hint">{action.dated.hint}</span>
        {/if}
      {/if}

      <button type="submit" class="v2-btn v2-btn-primary">Apply</button>
      <button type="button" class="v2-btn" onclick={back}>Back</button>
    </form>
  {:else}
    <select class="v2-input" bind:value={picked} aria-label="Choose a bulk action">
      <option value="">Actions</option>
      {#each actions as a (a.key)}<option value={a.key}>{a.label}</option>{/each}
      <option value="delete">Delete</option>
    </select>
  {/if}
</div>

<style>
  .v2-bulkbar {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    padding: 10px 12px;
    border: 1px solid var(--v2-line);
    border-radius: 10px;
    background: var(--v2-card);
    margin: 8px var(--v2-pad) 0;
  }
  .v2-bulkbar form {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .v2-bulkbar .v2-input {
    width: auto;
    max-width: 100%;
  }
  /* Phone: dock above the tab bar, full width, comfortable tap targets. */
  @media (max-width: 768px) {
    .v2-bulkbar {
      position: fixed;
      left: 8px;
      right: 8px;
      bottom: calc(var(--v2-tabbar-h, 56px) + 8px);
      z-index: 40;
      margin: 0;
      box-shadow: 0 2px 12px rgba(0, 0, 0, 0.12);
    }
    .v2-bulkbar :global(.v2-btn),
    .v2-bulkbar .v2-input {
      min-height: 44px;
    }
  }
</style>

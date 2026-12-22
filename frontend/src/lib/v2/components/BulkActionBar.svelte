<script lang="ts">
  import { enhance } from '$app/forms';
  import type { BulkAction } from '#lib/v2/bulk.js';

  let {
    ids,
    actions,
    onclear,
    ondone
  }: {
    ids: string[];
    actions: BulkAction[];
    onclear: () => void;
    ondone: () => void;
  } = $props();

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

  const submit =
    () =>
    async ({
      update
    }: {
      update: (options: { reset: boolean; navigate: boolean }) => Promise<void>;
    }) => {
      // Following `?/bulkUpdate` to where it lands would drop the list's filters.
      await update({ reset: false, navigate: false });
      back();
      ondone();
    };
</script>

<div class="v2-bulkbar" role="region" aria-label="Bulk actions">
  <span class="v2-num">{ids.length} selected</span>
  <button type="button" class="v2-btn" onclick={onclear}>Clear</button>

  {#if picked === 'delete'}
    <form method="POST" action="?/bulkDelete" use:enhance={submit}>
      {#each ids as id (id)}<input type="hidden" name="ids" value={id} />{/each}
      {#if !armed}
        <button type="button" class="v2-btn" onclick={() => (armed = true)}>
          Delete {ids.length}
        </button>
      {:else}
        <span>Delete {ids.length} for good?</span>
        <button type="submit" class="v2-btn v2-btn-primary">Confirm</button>
        <button type="button" class="v2-btn" onclick={() => (armed = false)}>Cancel</button>
      {/if}
      <button type="button" class="v2-btn" onclick={back}>Back</button>
    </form>
  {:else if action}
    <form method="POST" action="?/bulkUpdate" use:enhance={submit}>
      {#each ids as id (id)}<input type="hidden" name="ids" value={id} />{/each}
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

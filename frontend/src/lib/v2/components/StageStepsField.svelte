<script lang="ts">
  import { tick, untrack } from 'svelte';
  import { ArrowDown, ArrowUp, Plus, X } from '@lucide/svelte';

  /** The steps of one stage, in order, sent as JSON in `steps`. */
  let { steps }: { steps: { id: string; label: string }[] } = $props();

  // The API's own limits.
  const MOST = 20;
  const LONGEST = 200;

  let nextKey = 0;
  const row = (step: { id: string; label: string }) => ({ ...step, key: nextKey++ });
  // The form is mounted afresh for each stage.
  let rows = $state(untrack(() => steps.map(row)));
  let list: HTMLElement | undefined = $state();

  async function add() {
    rows.push(row({ id: '', label: '' }));
    await tick();
    list?.querySelector<HTMLElement>('li:last-child input')?.focus();
  }

  function move(from: number, to: number) {
    const [moved] = rows.splice(from, 1);
    rows.splice(to, 0, moved);
  }
</script>

<div class="v2-field v2-sfp-wide">
  <span class="head" id="stage-steps">Steps to finish before moving on</span>
  <input
    type="hidden"
    name="steps"
    value={JSON.stringify(rows.map(({ id, label }) => ({ id, label })))}
  />
  <ol bind:this={list} aria-labelledby="stage-steps">
    {#each rows as step, i (step.key)}
      <li>
        <input
          class="v2-input"
          aria-label="Step {i + 1}"
          maxlength={LONGEST}
          placeholder="Budget confirmed"
          bind:value={step.label}
        />
        <button
          class="v2-btn icon"
          type="button"
          aria-label="Move step {i + 1} up"
          disabled={i === 0}
          onclick={() => move(i, i - 1)}
        >
          <ArrowUp size={14} />
        </button>
        <button
          class="v2-btn icon"
          type="button"
          aria-label="Move step {i + 1} down"
          disabled={i === rows.length - 1}
          onclick={() => move(i, i + 1)}
        >
          <ArrowDown size={14} />
        </button>
        <button
          class="v2-btn icon"
          type="button"
          aria-label="Remove step {i + 1}"
          onclick={() => rows.splice(i, 1)}
        >
          <X size={14} />
        </button>
      </li>
    {/each}
  </ol>
  {#if rows.length < MOST}
    <button class="v2-btn v2-btn-sm" type="button" onclick={add}><Plus size={13} />Add step</button>
  {/if}
  <p class="v2-hint">
    People tick these off on the deal. It cannot move to a later stage or be won until they are all
    done. It can always go back or be lost.
  </p>
</div>

<style>
  .head {
    display: block;
    margin-bottom: 5px;
    font-size: var(--v2-text-sm);
    font-weight: 550;
  }
  ol {
    display: grid;
    gap: 6px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  ol:not(:empty) {
    margin-bottom: 8px;
  }
  li {
    display: flex;
    gap: 4px;
  }
  li .v2-input {
    flex: 1;
    min-width: 0;
  }
  .icon {
    flex: none;
    justify-content: center;
    padding-inline: 9px;
  }
  @media (max-width: 768px) {
    .v2-btn {
      min-height: 44px;
    }
    .icon {
      min-width: 40px;
      padding-inline: 0;
    }
  }
</style>

<script lang="ts">
  import { tick } from 'svelte';
  import { enhance } from '#lib/enhance.js';
  import { Check } from '@lucide/svelte';

  /**
   * The stages a deal walks, each one a way to move it there. The next stage is
   * one press. Any other, and closing, asks first: it changes the forecast.
   * Closing also asks for the day: until then the date is only an expectation.
   */
  type Stage = { code: string; label: string; kind: string };
  let {
    stages,
    current,
    today,
    error = null
  }: { stages: Stage[]; current: string; today: string; error?: string | null } = $props();

  let open = $derived(stages.filter((s) => s.kind === 'open'));
  let closed = $derived(stages.filter((s) => s.kind !== 'open'));
  let at = $derived(open.findIndex((s) => s.code === current));
  let ended = $derived(closed.find((s) => s.code === current) ?? null);
  let next = $derived(at >= 0 ? (open[at + 1] ?? null) : null);

  let picked = $state<Stage | null>(null);
  let busy = $state(false);
  let form: HTMLFormElement | undefined = $state();

  // The pressed button goes away each time, so focus is handed on by hand.
  async function pick(stage: Stage | null) {
    const from = picked;
    picked = stage;
    await tick();
    form
      ?.querySelector<HTMLElement>(stage ? '[data-confirm]' : `[data-stage="${from?.code}"]`)
      ?.focus();
  }
</script>

<form
  bind:this={form}
  method="POST"
  action="?/stage"
  class="path"
  aria-label="Stage"
  use:enhance={() => {
    busy = true;
    return async ({ update }) => {
      await update({ reset: false });
      busy = false;
      picked = null;
      await tick();
      form?.querySelector<HTMLElement>('[aria-current]')?.focus();
    };
  }}
>
  <ol>
    {#each open as stage, i (stage.code)}
      {@const done = Boolean(ended) || i < at}
      <li class:done class:now={i === at} class:picked={picked?.code === stage.code}>
        {#if i === at}
          <span class="name" aria-current="step" tabindex="-1">{stage.label}</span>
        {:else}
          <button
            type="button"
            class="name"
            data-stage={stage.code}
            aria-label="Move to {stage.label}"
            title="Move to {stage.label}"
            disabled={busy}
            onclick={() => pick(stage)}
          >
            {#if done}<Check size={12} aria-hidden="true" />{/if}{stage.label}
          </button>
        {/if}
      </li>
    {/each}
  </ol>

  <div class="acts">
    {#if picked}
      <span role="status">
        Move to <b>{picked.label}</b>?
        {picked.kind === 'open'
          ? 'Its time in stage starts again.'
          : 'It leaves the open pipeline.'}
      </span>
      {#if picked.kind !== 'open'}
        <label class="day">
          Closed on
          <input
            class="v2-input"
            type="date"
            name="closed_on"
            value={today}
            required
            data-confirm
          />
        </label>
      {/if}
      <button
        class="v2-btn v2-btn-sm v2-btn-primary"
        name="stage"
        value={picked.code}
        data-confirm
        disabled={busy}
      >
        {busy ? 'Moving…' : 'Move'}
      </button>
      <button type="button" class="v2-btn v2-btn-sm" onclick={() => pick(null)}>Cancel</button>
    {:else if ended}
      <span class="ended" class:won={ended.kind === 'won'}>{ended.label}</span>
      <span class="v2-muted">Pick a stage to reopen it.</span>
    {:else}
      {#if next}
        <button
          class="v2-btn v2-btn-sm v2-btn-primary"
          name="stage"
          value={next.code}
          disabled={busy}
        >
          {busy ? 'Moving…' : `Move to ${next.label}`}
        </button>
      {/if}
      {#each closed as stage (stage.code)}
        <button
          type="button"
          class="v2-btn v2-btn-sm"
          data-stage={stage.code}
          disabled={busy}
          onclick={() => pick(stage)}
        >
          {stage.label}
        </button>
      {/each}
    {/if}
  </div>
  {#if error}<p class="v2-error" role="alert">{error}</p>{/if}
</form>

<style>
  .path {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 16px;
  }
  ol {
    display: flex;
    flex: 1 1 340px;
    gap: 4px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    flex: 1;
    min-width: 0;
    border-top: 4px solid var(--v2-line);
    border-radius: 2px;
  }
  li.done {
    border-color: var(--v2-moss);
  }
  li.now {
    border-color: var(--v2-accent);
  }
  li.picked {
    border-color: var(--v2-ink);
  }
  .name {
    display: flex;
    align-items: center;
    gap: 4px;
    width: 100%;
    min-height: 28px;
    padding: 2px 2px 0;
    border: 0;
    background: none;
    color: var(--v2-slate);
    font: inherit;
    font-size: var(--v2-text-sm);
    text-align: left;
    overflow-wrap: anywhere;
  }
  button.name {
    cursor: pointer;
  }
  button.name:hover {
    color: var(--v2-ink);
    text-decoration: underline;
  }
  .name:focus-visible {
    outline: 2px solid var(--v2-accent);
    outline-offset: 1px;
  }
  .now .name {
    color: var(--v2-ink);
    font-weight: 650;
  }
  .acts {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    font-size: var(--v2-text-sm);
  }
  .day {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .day .v2-input {
    width: auto;
  }
  .ended {
    color: var(--v2-rust);
    font-weight: 650;
  }
  .ended.won {
    color: var(--v2-moss);
  }
  .v2-error {
    flex-basis: 100%;
    margin: 0;
  }
  @media (max-width: 768px) {
    .name,
    .acts .v2-btn {
      min-height: 44px;
    }
  }
</style>

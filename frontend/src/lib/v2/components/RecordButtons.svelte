<script lang="ts">
  /**
   * The buttons an admin added to this record (automation rules set off by a
   * click). Nothing is drawn when there are none. The API decides who sees
   * which and checks every click again.
   *
   * They are asked for after the page shows, and again whenever its load hands
   * over a new `record`, since an edit can change which buttons apply.
   */
  import { tick } from 'svelte';
  import { invalidateAll } from '$app/navigation';
  import { resolve } from '$app/paths';
  import type { components } from '#lib/api-schema.js';

  type Button = components['schemas']['Button'];

  let { object, record }: { object: string; record: { id: string } } = $props();

  const uid = $props.id();
  let buttons = $state.raw<Button[]>([]);
  let open = $state.raw<Button | null>(null);
  let answer = $state('');
  let busy = $state(false);
  let error = $state('');
  let done = $state('');

  $effect(() => {
    const stop = new AbortController();
    void load(object, record.id, stop.signal);
    return () => stop.abort();
  });

  // Another record opened in the same page starts clean.
  $effect(() => {
    void record.id;
    open = null;
    error = '';
    done = '';
  });

  async function load(key: string, id: string, signal: AbortSignal) {
    try {
      const path = resolve(`api/record-buttons/${encodeURIComponent(key)}/${id}`);
      const response = await fetch(path, { signal });
      const body = response.ok ? await response.json() : null;
      if (!signal.aborted) buttons = body?.buttons ?? [];
    } catch {
      if (!signal.aborted) buttons = [];
    }
  }

  async function choose(button: Button) {
    error = '';
    done = '';
    answer = '';
    if (!button.confirm && !button.ask) return run(button);
    open = button;
    await tick();
    document.getElementById(button.ask ? `${uid}-answer` : `${uid}-go`)?.focus();
  }

  async function run(button: Button) {
    if (busy) return;
    busy = true;
    error = '';
    const at = record.id;
    let refusal: string | null = 'Could not run this. Try again.';
    try {
      const response = await fetch(resolve(`api/record-buttons/click/${button.id}`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ record: at, answer })
      });
      refusal = (await response.json()).error;
    } catch {
      // A dropped connection keeps the sentence above.
    }
    if (record.id === at) {
      if (refusal) {
        error = refusal;
      } else {
        open = null;
        done = `${button.label}: done.`;
        await invalidateAll();
      }
    }
    busy = false;
  }
</script>

{#if buttons.length || error || done}
  <div class="v2-pad rb">
    {#if open}
      {@const button = open}
      <form
        class="rb-ask"
        onsubmit={(e) => {
          e.preventDefault();
          void run(button);
        }}
      >
        {#if button.ask}
          <label for="{uid}-answer">{button.ask}</label>
          <input
            id="{uid}-answer"
            class="v2-input"
            maxlength="500"
            autocomplete="off"
            required
            bind:value={answer}
          />
        {:else}
          <span>{button.label}?</span>
        {/if}
        <button id="{uid}-go" class="v2-btn v2-btn-primary" type="submit" disabled={busy}>
          {button.label}
        </button>
        <button class="v2-btn" type="button" disabled={busy} onclick={() => (open = null)}>
          Cancel
        </button>
      </form>
    {:else}
      {#each buttons as button (button.id)}
        <button class="v2-btn" type="button" disabled={busy} onclick={() => choose(button)}>
          {button.label}
        </button>
      {/each}
    {/if}
    {#if error}<p class="v2-error" role="alert">{error}</p>{/if}
    {#if done}<span class="v2-sub" role="status">{done}</span>{/if}
  </div>
{/if}

<style>
  .rb {
    display: flex;
    flex: none;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    padding-top: 12px;
  }
  .rb-ask {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-size: var(--v2-text-md);
  }
  .rb-ask .v2-input {
    width: 320px;
    max-width: 100%;
  }
  .rb .v2-error {
    margin: 0;
  }
  @media (max-width: 768px) {
    .rb .v2-btn,
    .rb-ask .v2-input {
      min-height: 44px;
    }
    .rb-ask,
    .rb-ask .v2-input {
      width: 100%;
    }
  }
</style>

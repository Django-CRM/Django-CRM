<script lang="ts">
  /** The confirm step for closing a parent ticket. */
  import { untrack } from 'svelte';
  import { enhance } from '#lib/enhance.js';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { CASE_STATUS_TONE } from '#lib/v2/enums.js';
  import { cascadeSummary } from './close.js';
  import type { PageData } from './$types';

  let {
    ticket,
    close,
    open = $bindable()
  }: {
    ticket: PageData['ticket'];
    close: NonNullable<PageData['close']>;
    open: boolean;
  } = $props();

  let hasOpenChildren = $derived(close.descendants.length > 0);
  // Starts where the org set it; the person closing can always move it.
  let cascade = $state(untrack(() => hasOpenChildren && close.cascade_default === true));
</script>

<!--
          The confirm step for closing a parent. It names the tickets that go
          with it before anything happens, because they may belong to someone
          else and nobody is asked twice.

          The list is the subtree the API would actually close: open, active
          descendants of THIS ticket. Not the whole tree it sits in, which is
          what `/tree/` returns and what the earlier unwired version of this
          feature showed.
        -->

<div class="v2-card v2-close-panel">
  <form
    method="POST"
    action="?/closeWithChildren"
    use:enhance={() =>
      async ({ update }) => {
        await update();
        open = false;
      }}
  >
    <div style="font-weight:600;font-size:var(--v2-text-md)">Close {ticket.name}</div>
    <p class="v2-sub" style="font-size:var(--v2-text-sm);margin:6px 0 0;line-height:1.5">
      {cascadeSummary({
        count: close.descendants.length,
        truncated: close.truncated
      })}
    </p>

    {#if hasOpenChildren}
      <ul class="v2-close-list">
        {#each close.descendants as child (child.id)}
          <li>
            <span class="v2-close-name">{child.name}</span>
            <Pill tone={CASE_STATUS_TONE[child.status]}>{child.status}</Pill>
          </li>
        {/each}
      </ul>

      <label class="v2-close-check">
        <input type="checkbox" name="cascade" bind:checked={cascade} />
        <span>
          <span style="font-weight:600">Close these as well</span>
          <span class="v2-sub" style="display:block;font-size:var(--v2-text-xs);margin-top:2px">
            Each one gets a note saying it was closed with this ticket. Leave it unticked to close
            only this one.
          </span>
        </span>
      </label>

      <div class="v2-field" style="margin-top:12px">
        <label for="close-comment">Why (optional)</label>
        <textarea
          id="close-comment"
          class="v2-input"
          name="resolution_comment"
          rows="2"
          maxlength="1000"
          placeholder="Recorded against every ticket closed with this one"></textarea>
      </div>
    {/if}

    <div style="display:flex;gap:8px;margin-top:14px">
      <button class="v2-btn v2-btn-primary" type="submit">
        {cascade ? 'Close all of them' : 'Close this ticket'}
      </button>
      <button class="v2-btn" type="button" onclick={() => (open = false)}> Cancel </button>
    </div>
  </form>
</div>

<style>
  /* The confirm step for closing a parent. Everything in it stacks, so it
     holds at 390px without a media query of its own. */
  .v2-close-panel {
    padding: 15px 16px;
    margin-bottom: 18px;
  }
  .v2-close-list {
    list-style: none;
    margin: 10px 0 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
    max-height: 180px;
    overflow-y: auto;
  }
  .v2-close-list li {
    display: flex;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    font-size: var(--v2-text-sm);
  }
  /* The name truncates and the status pill never does: which tickets these are
     matters less than the fact that they are open. */
  .v2-close-name {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .v2-close-check {
    display: flex;
    gap: 9px;
    align-items: flex-start;
    margin-top: 13px;
    font-size: var(--v2-text-sm);
    cursor: pointer;
  }
  .v2-close-check input {
    margin-top: 2px;
    flex: none;
  }
</style>

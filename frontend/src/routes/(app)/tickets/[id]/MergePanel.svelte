<script lang="ts">
  /** Pick the ticket this one is merged into. */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import type { PageData, PageProps } from './$types';
  import './panels.css';

  let { data }: Pick<PageProps, 'data'> = $props();

  /*
   * Merging and unmerging confirm in the page, the same way closing a parent
   * does: picking a target (or pressing Unmerge on a row) only opens the
   * confirm step, and nothing is sent until its own button is pressed. The
   * picker itself is a GET form (`?merge=1&q=`), so searching works without
   * scripting; the candidates are the API's `merge-targets/`, never the list.
   */
  let mergeTarget = $state<PageData['merge']['targets'][number] | null>(null);
  let ticket = $derived(data.ticket);
</script>

<section class="v2-card merge-panel">
  <div style="font-weight:600;font-size:var(--v2-text-md)">
    Merge {ticket.name} into another ticket
  </div>
  <form method="GET" class="merge-search">
    <input type="hidden" name="merge" value="1" />
    <input
      class="v2-input"
      type="search"
      name="q"
      value={data.merge.q}
      maxlength="200"
      placeholder="Search by subject"
      aria-label="Search tickets to merge into"
    />
    <button class="v2-btn">Search</button>
    <a class="v2-btn" href={resolve(`tickets/${ticket.id}`)}>Cancel</a>
  </form>

  {#if data.merge.error}
    <p class="v2-error" style="margin:12px 0 0">{data.merge.error}</p>
  {:else if data.merge.targets.length === 0}
    <p class="v2-sub" style="font-size:var(--v2-text-sm);margin:12px 0 0">
      {data.merge.q
        ? 'No ticket you could merge this into matches that search.'
        : 'There is no ticket you could merge this into.'}
    </p>
  {:else}
    <ul class="merge-list">
      {#each data.merge.targets as target (target.id)}
        <li>
          <button
            type="button"
            class="merge-option"
            class:picked={mergeTarget?.id === target.id}
            onclick={() => (mergeTarget = target)}
          >
            <span class="merge-option-name">{target.name}</span>
            <span class="v2-sub" style="font-size:var(--v2-text-xs)">
              {target.status} · {target.priority}{target.account_name
                ? ` · ${target.account_name}`
                : ''}
            </span>
          </button>
        </li>
      {/each}
    </ul>
  {/if}

  {#if mergeTarget}
    <form method="POST" action="?/merge" use:enhance class="merge-confirm">
      <input type="hidden" name="into" value={mergeTarget.id} />
      <p style="margin:0;font-size:var(--v2-text-sm);line-height:1.5">
        "{ticket.name}" will be marked Duplicate and its comments, attachments, and emails will move
        into "{mergeTarget.name}". You can undo this from the target ticket.
      </p>
      <div class="merge-actions">
        <button class="v2-btn v2-btn-primary" type="submit">Merge</button>
        <button class="v2-btn" type="button" onclick={() => (mergeTarget = null)}> Cancel </button>
      </div>
    </form>
  {/if}
</section>

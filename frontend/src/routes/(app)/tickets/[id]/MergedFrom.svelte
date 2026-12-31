<script lang="ts">
  /** The tickets merged into this one, each of which can be taken back out. */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { relativeTime } from '#lib/v2/format.js';
  import { GitMerge } from '@lucide/svelte';
  import type { PageData, PageProps } from './$types';
  import './panels.css';

  let { data }: Pick<PageProps, 'data'> = $props();

  let unmergeSource = $state<PageData['mergedFrom'][number] | null>(null);
</script>

<section class="v2-card merge-panel">
  <div class="v2-label" style="display:flex;align-items:center;gap:6px">
    <GitMerge size={12} />Merged from
  </div>
  <ul class="merge-list">
    {#each data.mergedFrom as src (src.id)}
      <li class="merged-row">
        <div style="min-width:0">
          {#if src.restricted}
            <span class="merge-option-name">{src.name}</span>
          {:else}
            <a class="merge-option-name" href={resolve(`tickets/${src.id}`)}>
              {src.name}
            </a>
          {/if}
          {#if src.merged_at}
            <div class="v2-sub" style="font-size:var(--v2-text-xs)">
              merged {relativeTime(src.merged_at)}
            </div>
          {/if}
        </div>
        {#if src.can_unmerge && unmergeSource?.id !== src.id}
          <button class="v2-btn" type="button" onclick={() => (unmergeSource = src)}>
            Unmerge
          </button>
        {/if}
        {#if unmergeSource?.id === src.id}
          <form
            method="POST"
            action="?/unmerge"
            use:enhance={() =>
              async ({ update }) => {
                await update();
                unmergeSource = null;
              }}
            class="merge-confirm"
          >
            <input type="hidden" name="source_id" value={src.id} />
            <p style="margin:0;font-size:var(--v2-text-sm);line-height:1.5">
              "{src.name}" will be restored and its comments, attachments, and emails moved back out
              of this ticket.
            </p>
            <div class="merge-actions">
              <button class="v2-btn v2-btn-primary" type="submit">Unmerge</button>
              <button class="v2-btn" type="button" onclick={() => (unmergeSource = null)}>
                Cancel
              </button>
            </div>
          </form>
        {/if}
      </li>
    {/each}
  </ul>
</section>

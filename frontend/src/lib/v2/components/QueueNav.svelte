<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/state';
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { placeInQueue, readQueue, type RecordQueue } from '#lib/v2/record-queue.js';
  import { ChevronLeft, ChevronRight } from '@lucide/svelte';

  /** Previous and next through the list this record was opened from. */
  let queue = $state<RecordQueue | null>(null);
  let place = $derived(placeInQueue(queue, page.url.pathname));

  onMount(() => {
    queue = readQueue(sessionStorage);
  });
</script>

{#snippet step(href: string | null, label: string, Icon: typeof ChevronLeft)}
  {#if href}
    <a
      class="v2-btn v2-btn-sm"
      href={resolve(asInternalPath(href))}
      aria-label={label}
      title={label}
    >
      <Icon />
    </a>
  {:else}
    <span class="v2-btn v2-btn-sm none" aria-hidden="true"><Icon /></span>
  {/if}
{/snippet}

{#if place}
  <nav class="queue-nav" aria-label="Records in {place.label}">
    {@render step(place.previous, `Previous in ${place.label}`, ChevronLeft)}
    <a class="where" href={resolve(asInternalPath(place.back))}>
      <span class="v2-num">{place.number} of {place.total}</span>
      <span class="v2-word-wide">in {place.label}</span>
    </a>
    {@render step(place.next, `Next in ${place.label}`, ChevronRight)}
  </nav>
{/if}

<style>
  .queue-nav {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .queue-nav .v2-btn {
    width: 26px;
    min-height: 26px;
    padding: 0;
    justify-content: center;
  }
  .none {
    visibility: hidden;
  }
  .where {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    min-height: 26px;
    color: var(--v2-slate);
    font-size: var(--v2-text-sm);
    text-decoration: none;
    white-space: nowrap;
  }
  .where:hover {
    color: var(--v2-ink);
    text-decoration: underline;
  }
  @media (max-width: 768px) {
    .queue-nav .v2-btn {
      width: 44px;
      min-height: 44px;
    }
    .where {
      min-height: 44px;
    }
  }
</style>

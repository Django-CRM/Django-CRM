<script lang="ts">
  import type { Component } from 'svelte';
  import type { ReadonlyURL } from '$app/state';
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { withParams } from '#lib/v2/filters.js';

  /**
   * The layouts one list can be read in. Links, so a layout can be bookmarked
   * and the filters in the URL come along; `href` is for one on its own route.
   */
  let {
    views,
    current,
    url
  }: {
    views: { key: string; label: string; icon: Component; href?: string }[];
    current: string;
    url: ReadonlyURL;
  } = $props();
</script>

<!-- No preloading: the load remembers the view it is asked for, and hovering is not asking. -->
<div class="switch" role="group" aria-label="Layout" data-sveltekit-preload-data="false">
  {#each views as view (view.key)}
    {@const Icon = view.icon}
    <a
      href={resolve(asInternalPath(view.href ?? withParams(url, { view: view.key })))}
      aria-current={view.key === current ? 'true' : undefined}
    >
      <Icon size={14} aria-hidden="true" />{view.label}
    </a>
  {/each}
</div>

<style>
  .switch {
    display: inline-flex;
    gap: 2px;
    padding: 2px;
    border-radius: 7px;
    background: var(--v2-fill);
  }
  a {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 28px;
    padding: 0 10px;
    border-radius: 5px;
    color: var(--v2-slate);
    font-size: var(--v2-text-md);
    font-weight: 550;
    text-decoration: none;
    white-space: nowrap;
  }
  a:hover {
    color: var(--v2-ink);
  }
  a[aria-current] {
    background: var(--v2-ink);
    color: var(--v2-paper);
    font-weight: 640;
  }
  @media (max-width: 768px) {
    .switch {
      width: 100%;
    }
    a {
      flex: 1;
      justify-content: center;
      min-height: 40px;
    }
  }
</style>

<script lang="ts">
  import type { Component } from 'svelte';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { Plus, Sun, Columns3, LifeBuoy, Receipt, Target, CircleCheck } from '@lucide/svelte';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { dismissable } from '#lib/v2/menu.js';
  import { quickAdds, tabBar } from '#lib/v2/nav.js';
  import type { ModuleRow } from '#lib/v2/modules.js';

  /** The phone's bottom bar: the main lists, with New in the middle of them. */
  let {
    modules,
    terminology
  }: { modules: ModuleRow[] | null; terminology?: Record<string, string> | null } = $props();

  const ICONS: Record<string, Component> = {
    Sun,
    Columns3,
    LifeBuoy,
    Receipt,
    Target,
    CircleCheck
  };

  let tabs = $derived(tabBar(modules, terminology));
  let adds = $derived(quickAdds(modules));
  let middle = $derived(Math.ceil(tabs.length / 2));

  const isActive = (href: string, exact: boolean | undefined) =>
    exact ? page.url.pathname === href : page.url.pathname.startsWith(href);
</script>

{#snippet links(items: typeof tabs)}
  {#each items as tab (tab.href)}
    {@const Icon = ICONS[tab.icon]}
    <a
      class="item"
      href={resolve(asInternalPath(tab.href))}
      aria-current={isActive(tab.href, tab.exact) ? 'page' : undefined}
    >
      <span class="icon"><Icon /></span>
      <span class="word">{tab.label}</span>
    </a>
  {/each}
{/snippet}

<nav class="v2-tabbar" aria-label="Sections">
  {@render links(tabs.slice(0, middle))}
  {#if adds.length}
    <details class="v2-menu" {@attach dismissable()}>
      <summary class="item">
        <span class="icon new"><Plus /></span>
        <span class="word">New</span>
      </summary>
      <ul>
        {#each adds as add (add.href)}
          <li><a href={resolve(asInternalPath(add.href))}><Plus />{add.label}</a></li>
        {/each}
      </ul>
    </details>
  {/if}
  {@render links(tabs.slice(middle))}
</nav>

<style>
  details,
  .item {
    flex: 1 1 0;
    min-width: 0;
  }
  .item {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 3px;
    height: 100%;
    color: var(--v2-slate);
    font-size: var(--v2-text-xs);
    font-weight: 500;
    line-height: 1.2;
    text-decoration: none;
    cursor: pointer;
  }
  .word {
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .icon {
    display: grid;
    place-items: center;
    width: 52px;
    height: 28px;
    border-radius: 14px;
  }
  .icon :global(svg) {
    width: 20px;
    height: 20px;
    stroke-width: 1.9;
  }
  /* Where you are is weight, ink and a filled shape, never colour alone. */
  .item[aria-current='page'] {
    color: var(--v2-ink);
    font-weight: 650;
  }
  .item[aria-current='page'] .icon {
    background: var(--v2-accent-soft);
    color: var(--v2-accent);
  }
  .new {
    background: var(--v2-accent);
    color: #fff;
  }
  :global(.dark) .new {
    color: #0e1420;
  }
  .item:focus-visible {
    outline-offset: -3px;
    border-radius: 10px;
  }
  @media (forced-colors: active) {
    .item[aria-current='page'] .icon,
    .new {
      border: 2px solid;
    }
  }
</style>

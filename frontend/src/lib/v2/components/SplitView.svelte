<script lang="ts" generics="T extends { id: string }">
  import type { Snippet } from 'svelte';
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';

  /**
   * A list beside a preview of the row picked in it, for reading through a
   * queue without opening and closing each record.
   *
   * The list is one Tab stop: arrow keys, Home and End move through it, so the
   * preview is one Tab away instead of fifty. On a phone there is no room for a
   * preview and each row is a plain link to its record.
   */
  let {
    items,
    label,
    href,
    row,
    preview,
    pick,
    footer
  }: {
    items: T[];
    label: string;
    href: (item: T) => string;
    row: Snippet<[T]>;
    preview: Snippet<[T]>;
    pick?: Snippet<[T, number]>;
    footer?: Snippet;
  } = $props();

  let openId = $state<string | null>(null);
  let index = $derived(
    Math.max(
      0,
      items.findIndex((item) => item.id === openId)
    )
  );
  let current = $derived(items[index]);
  let list = $state<HTMLUListElement>();

  function move(event: KeyboardEvent) {
    const last = items.length - 1;
    const to = {
      ArrowDown: Math.min(index + 1, last),
      ArrowUp: Math.max(index - 1, 0),
      Home: 0,
      End: last
    }[event.key];
    if (to === undefined) return;
    event.preventDefault();
    openId = items[to].id;
    list?.querySelectorAll<HTMLButtonElement>('button.open')[to]?.focus();
  }
</script>

<div class="split">
  <div class="side">
    <ul bind:this={list} aria-label={label}>
      {#each items as item, i (item.id)}
        <li class:on={i === index}>
          {#if pick}{@render pick(item, i === index ? 0 : -1)}{/if}
          <button
            type="button"
            class="open"
            tabindex={i === index ? 0 : -1}
            aria-current={i === index ? 'true' : undefined}
            onclick={() => (openId = item.id)}
            onkeydown={move}
          >
            {@render row(item)}
          </button>
          <a class="link" href={resolve(asInternalPath(href(item)))}>{@render row(item)}</a>
        </li>
      {/each}
    </ul>
    {@render footer?.()}
  </div>
  {#if current}
    <section aria-label="Preview">{@render preview(current)}</section>
  {/if}
</div>

<style>
  .split {
    display: grid;
    grid-template-columns: minmax(320px, 400px) minmax(0, 1fr);
    height: 100%;
    min-height: 0;
    border-top: 1px solid var(--v2-line);
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .side {
    overflow-y: auto;
    border-right: 1px solid var(--v2-line);
    background: var(--v2-card);
  }
  li {
    display: flex;
    align-items: center;
    padding-left: var(--v2-pad);
    border-bottom: 1px solid var(--v2-line-soft);
    box-shadow: inset 3px 0 transparent;
  }
  li:hover {
    background: var(--v2-hover);
  }
  li.on {
    background: var(--v2-accent-soft);
    box-shadow: inset 3px 0 var(--v2-accent);
  }
  .open,
  .link {
    flex: 1;
    min-width: 0;
    padding: 7px 14px 7px 8px;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: left;
    text-decoration: none;
    cursor: pointer;
  }
  .open:focus-visible {
    outline-offset: -2px;
  }
  .link {
    display: none;
  }
  section {
    overflow-y: auto;
    padding: 18px var(--v2-pad) 28px;
  }
  @media (max-width: 768px) {
    .split {
      display: block;
      height: auto;
    }
    .side {
      border-right: 0;
    }
    .open,
    section {
      display: none;
    }
    .link {
      display: block;
      padding-block: 10px;
    }
    li.on {
      background: none;
      box-shadow: none;
    }
  }
</style>

<script lang="ts">
  import type { Component, Snippet } from 'svelte';
  import { ChevronDown } from '@lucide/svelte';

  /** A button that opens a short list of `<li>`s, each a link or a button. */
  let {
    label,
    about,
    icon: Icon,
    primary = false,
    children
  }: {
    label: string;
    /** What the menu acts on, spoken after the label where a page repeats it. */
    about?: string;
    icon?: Component;
    primary?: boolean;
    children: Snippet;
  } = $props();

  let menu = $state<HTMLDetailsElement>();

  /** Escape hands focus back to the button; choosing or clicking away just closes. */
  function close(event: MouseEvent | KeyboardEvent) {
    if (!menu?.open) return;
    if (event instanceof KeyboardEvent) {
      if (event.key !== 'Escape') return;
      menu.querySelector('summary')?.focus();
    } else if ((event.target as Element).closest('summary') === menu.querySelector('summary')) {
      return;
    }
    menu.open = false;
  }
</script>

<svelte:window onclick={close} onkeydown={close} />

<details class="v2-menu" bind:this={menu}>
  <summary class="v2-btn" class:v2-btn-primary={primary}>
    {#if Icon}<Icon />{/if}{label}{#if about}<span class="v2-sr-only">
        {` ${about}`}
      </span>{/if}<ChevronDown />
  </summary>
  <ul>{@render children()}</ul>
</details>

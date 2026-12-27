<script lang="ts">
  import type { Component, Snippet } from 'svelte';
  import { ChevronDown } from '@lucide/svelte';
  import { dismissable } from '#lib/v2/menu.js';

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
</script>

<details class="v2-menu" {@attach dismissable('a, button')}>
  <summary class="v2-btn" class:v2-btn-primary={primary}>
    {#if Icon}<Icon />{/if}<span class:v2-word-wide={Icon && !primary}>
      {label}
    </span>{#if about}<span class="v2-sr-only">
        {` ${about}`}
      </span>{/if}<ChevronDown />
  </summary>
  <ul>{@render children()}</ul>
</details>

<script lang="ts">
  import type { Snippet } from 'svelte';

  /**
   * A status pill. Tinted background, never a solid fill. Solid reads as a
   * button, and only actions get solid colour.
   *
   * Accent is deliberately not an available tone: it belongs to actions and
   * to "this needs you now", never to a status a record happens to be in.
   */
  let {
    tone = 'slate',
    dot = false,
    children
  }: {
    tone?: 'ink' | 'slate' | 'clay' | 'rust' | 'moss';
    dot?: boolean;
    children: Snippet;
  } = $props();

  const VAR = {
    ink: 'var(--v2-ink)',
    slate: 'var(--v2-slate)',
    clay: 'var(--v2-clay)',
    rust: 'var(--v2-rust)',
    moss: 'var(--v2-moss)'
  };

  let color = $derived(VAR[tone] ?? VAR.slate);
</script>

<span class="v2-pill" style="--tone:{color}">
  {#if dot}<i class="v2-pill-dot"></i>{/if}
  {@render children()}
</span>

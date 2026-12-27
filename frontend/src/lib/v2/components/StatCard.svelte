<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';

  /**
   * A stat tile. The value is tabular so a changing figure never reflows the
   * tile it sits in. With `href` the whole tile opens the list behind the figure.
   */
  let {
    label,
    value,
    tone = 'ink',
    detail = null,
    href = null
  }: {
    label: string;
    value: string;
    tone?: 'ink' | 'slate' | 'clay' | 'rust' | 'moss';
    detail?: string | null;
    href?: string | null;
  } = $props();

  const VAR = {
    ink: 'var(--v2-ink)',
    slate: 'var(--v2-slate)',
    clay: 'var(--v2-clay)',
    rust: 'var(--v2-rust)',
    moss: 'var(--v2-moss)'
  };
</script>

{#snippet body()}
  <div class="v2-label">{label}</div>
  <div class="v2-stat-line">
    <span class="v2-stat-value v2-num" style="color:{VAR[tone] ?? VAR.ink}">{value}</span>
    {#if detail}<span class="v2-stat-detail">{detail}</span>{/if}
  </div>
{/snippet}

{#if href}
  <a class="v2-stat" href={resolve(asInternalPath(href))}>{@render body()}</a>
{:else}
  <div class="v2-stat">{@render body()}</div>
{/if}

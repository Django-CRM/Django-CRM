<script lang="ts">
  import type { Snippet } from 'svelte';
  import QueueNav from '#lib/v2/components/QueueNav.svelte';

  /**
   * `center` narrows the header to a form column so it sits above a centred
   * `.v2-form` (or other centred body) rather than spanning the full width.
   * `width` overrides that column's outer width for pages whose body is wider
   * than the standard 640px form, pass the body's own max-width.
   *
   * `leading` renders before the title block. An avatar or record mark. It is
   * centred against the text so it sits beside the name, not the crumb.
   *
   * `title` also names the browser tab. A `record` header also steps through the
   * list the record was opened from.
   */
  let {
    title,
    record = false,
    center = false,
    width,
    leading,
    sub,
    crumb,
    actions
  }: {
    title: string;
    record?: boolean;
    center?: boolean;
    width?: string;
    leading?: Snippet;
    sub?: Snippet;
    crumb?: Snippet;
    actions?: Snippet;
  } = $props();
</script>

<svelte:head>
  <title>{title} · BottleCRM</title>
</svelte:head>

<header
  class="v2-header"
  class:is-centered={center}
  style={center && width ? `--v2-header-col:${width}` : null}
>
  {#if leading}<div style="align-self:center;flex:none">{@render leading()}</div>{/if}
  <div style="min-width:0">
    {#if crumb}<div class="v2-crumb">{@render crumb()}</div>{/if}
    <h1 class={record ? 'v2-record-title' : 'v2-page-title'}>{title}</h1>
    {#if sub}<div class="v2-sub" style="margin-top:5px">{@render sub()}</div>{/if}
  </div>
  {#if actions || record}
    <div class="v2-actions">
      {#if record && !center}<QueueNav />{/if}
      {@render actions?.()}
    </div>
  {/if}
</header>

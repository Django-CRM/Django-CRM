<script lang="ts">
  import type { Snippet } from 'svelte';

  /**
   * The optional half of a new-record form, closed until asked for. Closed
   * fields still submit. `problem` opens it, and never closes it: that would
   * hide the field somebody is in the middle of correcting.
   */
  let { problem = false, children }: { problem?: boolean; children: Snippet } = $props();
</script>

<details
  class="more"
  {@attach (node) => {
    if (problem) node.open = true;
  }}
>
  <summary class="v2-btn">More details</summary>
  <div class="more-body">{@render children()}</div>
</details>

<style>
  .more {
    margin: 4px 0 18px;
  }
  .more summary {
    display: inline-flex;
    min-height: var(--v2-tap);
    list-style: none;
  }
  .more summary::-webkit-details-marker {
    display: none;
  }
  .more-body {
    margin-top: 16px;
  }
</style>

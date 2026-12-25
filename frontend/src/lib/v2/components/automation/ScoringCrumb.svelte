<script lang="ts">
  import { resolve } from '$app/paths';
  import { ChevronLeft } from '@lucide/svelte';
</script>

<a href={resolve('settings/scoring-rules')}><ChevronLeft size={13} />Lead scoring</a>

<style>
  a {
    display: inline-flex;
    align-items: center;
    gap: 2px;
  }
</style>

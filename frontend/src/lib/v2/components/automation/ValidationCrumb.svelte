<script lang="ts">
  import { resolve } from '$app/paths';
  import { ChevronLeft } from '@lucide/svelte';
</script>

<a href={resolve('settings/validation-rules')}><ChevronLeft size={13} />Validation rules</a>

<style>
  a {
    display: inline-flex;
    align-items: center;
    gap: 2px;
  }
</style>

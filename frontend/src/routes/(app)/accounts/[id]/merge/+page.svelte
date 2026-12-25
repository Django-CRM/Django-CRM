<script lang="ts">
  import MergeCompare from '#lib/v2/components/MergeCompare.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

<MergeCompare {data} {form} />

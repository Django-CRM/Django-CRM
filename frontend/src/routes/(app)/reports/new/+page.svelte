<script lang="ts">
  import { resolve } from '$app/paths';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import ReportBuilder from '#lib/v2/components/ReportBuilder.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

<PageHeader title="New report">
  {#snippet crumb()}<a href={resolve('reports')}>Reports</a> ›{/snippet}
  {#snippet sub()}Pick a list, choose what to group it by, and save it to open again.{/snippet}
</PageHeader>

<ReportBuilder {data} result={form} cancelHref="/reports" />

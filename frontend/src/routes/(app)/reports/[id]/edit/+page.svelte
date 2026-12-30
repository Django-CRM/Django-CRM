<script lang="ts">
  import { resolve } from '$app/paths';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import ReportBuilder from '#lib/v2/components/ReportBuilder.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

<PageHeader title="Edit report">
  {#snippet crumb()}<a href={resolve('reports')}>Reports</a> ›{/snippet}
  {#snippet sub()}{data.report.name}{/snippet}
</PageHeader>

<ReportBuilder {data} result={form} saved={data.report} cancelHref="/reports/{data.report.id}" />

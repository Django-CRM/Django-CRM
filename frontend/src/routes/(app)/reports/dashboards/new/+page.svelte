<script lang="ts">
  import { resolve } from '$app/paths';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import DashboardForm from '#lib/v2/components/DashboardForm.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

<PageHeader title="New dashboard">
  {#snippet crumb()}<a href={resolve('reports')}>Reports</a> ›{/snippet}
  {#snippet sub()}Put several of your reports on one page.{/snippet}
</PageHeader>

<DashboardForm reports={data.reports} most={data.most} result={form} cancelHref="/reports" />

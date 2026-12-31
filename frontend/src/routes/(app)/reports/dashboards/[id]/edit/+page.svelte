<script lang="ts">
  import { resolve } from '$app/paths';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import DashboardForm from '#lib/v2/components/DashboardForm.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
  let { dashboard } = $derived(data);
  let saved = $derived({
    name: dashboard.name,
    is_shared: dashboard.is_shared,
    reports: dashboard.reports.map((r) => r.id)
  });
</script>

<PageHeader title="Edit dashboard">
  {#snippet crumb()}<a href={resolve('reports')}>Reports</a> ›{/snippet}
</PageHeader>

<DashboardForm
  reports={data.reports}
  most={data.most}
  {saved}
  result={form}
  cancelHref="/reports/dashboards/{dashboard.id}"
/>

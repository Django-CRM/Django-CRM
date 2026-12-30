<script lang="ts">
  import { resolve } from '$app/paths';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import ReportFigures from '#lib/v2/components/ReportFigures.svelte';
  import { leavesOutConverted } from '#lib/v2/custom-reports.js';
  import { Download, Pencil } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
  let report = $derived(data.report);
</script>

<PageHeader title={report.name}>
  {#snippet crumb()}<a href={resolve('reports')}>Reports</a> ›{/snippet}
  {#snippet sub()}
    {data.about}
    {#if !report.is_shared}
      · Only you can see it
    {:else if report.is_mine}
      · Shared with everyone
    {:else}
      · Shared{report.owner_name ? ` by ${report.owner_name}` : ''}
    {/if}
  {/snippet}
  {#snippet actions()}
    {#if data.figures}
      <a class="v2-btn" href={resolve(`api/reports/${report.id}/export`)} data-sveltekit-reload>
        <Download />Download CSV
      </a>
    {/if}
    {#if report.is_mine}
      <a class="v2-btn v2-btn-primary" href={resolve(`reports/${report.id}/edit`)}>
        <Pencil />Edit
      </a>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  {#if form?.error}<p class="v2-pad v2-error" role="alert">{form.error}</p>{/if}

  {#if data.filters.length > 0 || data.kept > 0}
    <ul class="v2-pad filters" aria-label="Filters">
      {#each data.filters as filter (filter.label)}
        <li class="v2-chip"><b>{filter.label}</b> {filter.value}</li>
      {/each}
      {#if data.kept > 0}
        <li class="v2-chip">{data.kept} more {data.kept === 1 ? 'filter' : 'filters'}</li>
      {/if}
    </ul>
  {/if}

  <div class="figures">
    {#if data.figures}
      <ReportFigures
        data={data.figures}
        display={report.display}
        convertedLeft={leavesOutConverted(report.module, report.filters.converted?.[0])}
      />
    {:else}
      <p class="v2-pad v2-error" role="alert">{data.refused}</p>
    {/if}
  </div>

  {#if report.can_delete}
    <div class="v2-pad delete">
      <ConfirmAction
        action="?/delete"
        label="Delete report"
        confirmLabel="Delete it"
        explain={report.is_shared
          ? 'It goes for everyone. The records it counts are not touched.'
          : 'The records it counts are not touched.'}
      />
    </div>
  {/if}
</div>

<style>
  .filters {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin: 0;
    padding-top: 12px;
    list-style: none;
  }
  .figures {
    padding-top: 14px;
  }
  .delete {
    display: flex;
    padding-top: 22px;
    padding-bottom: 28px;
  }
  @media (max-width: 768px) {
    .delete :global(.v2-btn) {
      min-height: 44px;
    }
  }
</style>

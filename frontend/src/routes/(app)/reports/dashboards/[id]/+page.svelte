<script lang="ts">
  import { resolve } from '$app/paths';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import ReportFigures from '#lib/v2/components/ReportFigures.svelte';
  import { leavesOutConverted, whoSees } from '#lib/v2/custom-reports.js';
  import { ChartColumn, Pencil } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
  let dashboard = $derived(data.dashboard);
</script>

<PageHeader title={dashboard.name}>
  {#snippet crumb()}<a href={resolve('reports')}>Reports</a> ›{/snippet}
  {#snippet sub()}{whoSees(dashboard)}. The figures are of the records you can see.{/snippet}
  {#snippet actions()}
    {#if dashboard.is_mine}
      <a class="v2-btn v2-btn-primary" href={resolve(`reports/dashboards/${dashboard.id}/edit`)}>
        <Pencil />Edit
      </a>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  {#if form?.error}<p class="v2-pad v2-error" role="alert">{form.error}</p>{/if}

  {#if data.boxes.length > 0}
    <div class="v2-pad boxes">
      {#each data.boxes as box (box.report.id)}
        <section aria-labelledby="report-{box.report.id}">
          <header>
            <h2 class="v2-section" id="report-{box.report.id}">
              <a href={resolve(`reports/${box.report.id}`)}>{box.report.name}</a>
            </h2>
            {#if box.about && box.about !== box.report.name}
              <p class="v2-sub">{box.about}</p>
            {/if}
          </header>
          {#if box.figures}
            <ReportFigures
              data={box.figures}
              display={box.report.display}
              convertedLeft={leavesOutConverted(
                box.report.module,
                box.report.filters.converted?.[0]
              )}
              limit={8}
            />
          {:else}
            <p class="v2-pad v2-error" role="alert">{box.refused}</p>
          {/if}
        </section>
      {/each}
    </div>
  {:else}
    <EmptyState
      title="Nothing to show here"
      body="The reports on this dashboard were deleted, are not shared with you, or use a list that is switched off."
    >
      {#snippet icon()}<ChartColumn size={21} />{/snippet}
    </EmptyState>
  {/if}

  {#if dashboard.can_delete}
    <div class="v2-pad delete">
      <ConfirmAction
        action="?/delete"
        label="Delete dashboard"
        confirmLabel="Delete it"
        explain={dashboard.is_shared
          ? 'It goes for everyone. The reports on it stay.'
          : 'The reports on it stay.'}
      />
    </div>
  {/if}
</div>

<style>
  .boxes {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 400px), 1fr));
    gap: 14px;
    padding-top: 14px;
  }
  section {
    /* Figures inside line up with the box, not with the page. */
    --v2-pad: 16px;
    min-width: 0;
    padding: 14px 0 10px;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-card);
  }
  /* The box is the frame, so a table inside needs only its lines across. */
  section :global(.v2-table-wrap) {
    border-inline: 0;
    border-radius: 0;
  }
  header {
    padding: 0 16px 10px;
  }
  header p {
    margin: 2px 0 0;
  }
  header a {
    color: inherit;
    text-decoration: none;
  }
  header a:hover {
    text-decoration: underline;
  }
  .delete {
    display: flex;
    padding-top: 22px;
    padding-bottom: 28px;
  }
  @media (max-width: 768px) {
    header a {
      display: inline-flex;
      min-height: 44px;
      align-items: center;
    }
    .delete :global(.v2-btn) {
      min-height: 44px;
    }
  }
</style>

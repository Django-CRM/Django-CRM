<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { whoSees } from '#lib/v2/custom-reports.js';
  import { shortDate } from '#lib/v2/format.js';
  import { ChartColumn, ChevronRight, Plus } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data }: PageProps = $props();
</script>

<PageHeader title="Reports">
  {#snippet sub()}Your own reports, and the ones people here have shared.{/snippet}
  {#snippet actions()}
    {#if data.reports.length > 0}
      <a class="v2-btn" href={resolve('reports/dashboards/new')}><Plus />New dashboard</a>
    {/if}
    <a class="v2-btn v2-btn-primary" href={resolve('reports/new')}><Plus />New report</a>
  {/snippet}
</PageHeader>

{#snippet links(rows: { title: string; href: string; body?: string }[])}
  <ul class="links">
    {#each rows as row (row.href)}
      <li>
        <a href={resolve(asInternalPath(row.href))}>
          <span>
            <b>{row.title}</b>
            {#if row.body}<span class="v2-sub">{row.body}</span>{/if}
          </span>
          <ChevronRight size={16} aria-hidden="true" />
        </a>
      </li>
    {/each}
  </ul>
{/snippet}

<div class="v2-scroll">
  {#if data.dashboards.length > 0}
    <section class="v2-pad dashboards" aria-labelledby="dashboards">
      <h2 class="v2-section" id="dashboards">Dashboards</h2>
      {@render links(data.dashboards)}
    </section>
  {/if}
  {#if data.reports.length > 0}
    <div class="v2-table-wrap" style="margin-top:14px">
      <table class="v2-table v2-rows">
        <thead>
          <tr><th>Name</th><th>What it shows</th><th>Who sees it</th><th>Changed</th></tr>
        </thead>
        <tbody>
          {#each data.reports as report (report.id)}
            <tr>
              <td data-m="title">
                <a class="v2-row-link" href={resolve(`reports/${report.id}`)}>
                  <div class="v2-table-primary">{report.name}</div>
                </a>
              </td>
              <td data-m="meta">{report.about}</td>
              <td data-m="meta">{whoSees(report)}</td>
              <td data-m="hide">{shortDate(report.updated_at)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {:else}
    <EmptyState
      title="No reports yet"
      body="A report groups a list and counts it, or adds up its amounts. Start from one of these, or make your own."
    >
      {#snippet icon()}<ChartColumn size={21} />{/snippet}
    </EmptyState>
    <div class="v2-pad">{@render links(data.starting)}</div>
  {/if}

  {#if data.fixed.length > 0}
    <section class="v2-pad built-in" aria-labelledby="fixed-reports">
      <h2 class="v2-section" id="fixed-reports">Built-in reports</h2>
      {@render links(data.fixed)}
    </section>
  {/if}
</div>

<style>
  .built-in {
    padding-top: 26px;
    padding-bottom: 28px;
  }
  .dashboards {
    padding-top: 16px;
  }
  .links {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 8px;
    margin: 10px 0 0;
    padding: 0;
    list-style: none;
  }
  .links a {
    display: flex;
    min-height: 44px;
    height: 100%;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 14px;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-card);
    color: inherit;
    text-decoration: none;
  }
  .links a:hover {
    background: var(--v2-hover);
  }
  .links b {
    display: block;
    font-weight: 600;
  }
  .links a :global(svg) {
    flex: none;
    color: var(--v2-slate);
  }
</style>

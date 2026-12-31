<script lang="ts">
  import {
    charts,
    figureNotes,
    figureText,
    type Display,
    type ReportData
  } from '#lib/v2/custom-reports.js';
  import { count } from '#lib/v2/format.js';
  import { lineCharts, pieCharts } from '#lib/v2/report-charts.js';
  import ReportLine from '#lib/v2/components/ReportLine.svelte';
  import ReportPie from '#lib/v2/components/ReportPie.svelte';

  /** A custom report's figures as it asks to be drawn. Used by its page and its preview. */
  let {
    data,
    display,
    convertedLeft,
    limit = undefined
  }: {
    data: ReportData;
    display: Display;
    /** Say that converted leads are not counted. */
    convertedLeft: boolean;
    /** Rows to draw before stopping: the preview's, so the save form stays in reach. */
    limit?: number;
  } = $props();

  // A line and a pie are drawn whole; only rows are cut.
  let cut = $derived(limit && (display === 'table' || display === 'bar'));
  let shown = $derived(cut ? { ...data, rows: data.rows.slice(0, limit) } : data);
  let hidden = $derived(data.rows.length - shown.rows.length);
  let counting = $derived(data.measure === 'count');
  let empty = $derived(data.totals.every((t) => t.count === 0));
  let notes = $derived(figureNotes(data, convertedLeft));
</script>

{#snippet records(n: number)}{count(n)} {n === 1 ? 'record' : 'records'}{/snippet}

{#snippet table()}
  <div class="v2-table-wrap">
    <table class="v2-table">
      <thead>
        <tr>
          {#each data.groups as group (group.key)}<th>{group.label}</th>{/each}
          <th class="v2-r">{data.measure_label}</th>
          {#if !counting}<th class="v2-r">Records</th>{/if}
        </tr>
      </thead>
      <tbody>
        {#each shown.rows as row, i (i)}
          <tr>
            {#each row.groups as group, g (g)}
              <td data-m={g === 0 ? 'title' : 'meta'}>
                {#if g === 0}<div class="v2-table-primary">{group.label}</div>
                {:else}{group.label}{/if}
              </td>
            {/each}
            <td class="v2-r v2-num" data-m="tag">{figureText(data.measure, row)}</td>
            {#if !counting}
              <td class="v2-r v2-num" data-l="Records">{count(row.count)}</td>
            {/if}
          </tr>
        {/each}
        {#each data.totals as total (total.currency)}
          <tr class="totals">
            <td data-m="title" colspan={data.groups.length}>
              <div class="v2-table-primary">
                {data.measure === 'average' ? 'Overall' : 'Total'}{data.totals.length > 1
                  ? ` ${total.currency}`
                  : ''}
              </div>
            </td>
            <td class="v2-r v2-num" data-m="tag">{figureText(data.measure, total)}</td>
            {#if !counting}
              <td class="v2-r v2-num" data-l="Records">{count(total.count)}</td>
            {/if}
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
{/snippet}

{#snippet totals()}
  <dl class="total">
    {#each data.totals as total (total.currency)}
      <div>
        <dt>
          {data.measure === 'average' ? 'Overall' : 'Total'}{total.currency
            ? ` ${total.currency}`
            : ''}
        </dt>
        <dd class="v2-num">{figureText(data.measure, total)}</dd>
      </div>
    {/each}
  </dl>
{/snippet}

{#if empty}
  <p class="none v2-pad">
    {data.without_amount > 0
      ? 'None of the matching records has an amount.'
      : 'No records match these filters.'}
  </p>
{:else if display === 'number'}
  <div class="v2-pad numbers">
    {#each data.totals as total (total.currency)}
      <div>
        <div class="number v2-num">{figureText(data.measure, total)}</div>
        <div class="v2-sub">
          {data.measure_label}{#if !counting}, {@render records(total.count)}{/if}
        </div>
      </div>
    {/each}
  </div>
{:else if display === 'bar'}
  <div class="v2-pad charts">
    {#each charts(shown) as chart (chart.currency)}
      <figure>
        {#if chart.currency}<figcaption class="v2-label">{chart.currency}</figcaption>{/if}
        {#each chart.sections as section, i (i)}
          {#if section.heading !== null}<h3 class="v2-section">{section.heading}</h3>{/if}
          <ul>
            {#each section.bars as bar, j (j)}
              <li>
                <span class="label">{bar.label}</span>
                <span class="track" aria-hidden="true"><i style="width:{bar.width}%"></i></span>
                <span class="text v2-num">
                  {bar.text}
                  {#if !counting}<small>{@render records(bar.count)}</small>{/if}
                </span>
              </li>
            {/each}
          </ul>
        {/each}
      </figure>
    {/each}
    {@render totals()}
  </div>
{:else if display === 'line'}
  <div class="v2-pad charts">
    {#each lineCharts(data) as chart (chart.currency)}
      <figure>
        {#if chart.currency}<figcaption class="v2-label">{chart.currency}</figcaption>{/if}
        {#if chart.months.length > 0}
          <ReportLine {chart} measure={data.measure} label={data.measure_label} />
        {:else}
          <p class="v2-hint">None of these records has a date, so there is no line to draw.</p>
        {/if}
      </figure>
    {/each}
    {@render totals()}
  </div>
  <details>
    <summary class="v2-pad">Show the figures</summary>
    {@render table()}
  </details>
{:else if display === 'pie'}
  <div class="v2-pad charts">
    {#each pieCharts(data) as chart (chart.currency)}
      <figure>
        {#if chart.currency}<figcaption class="v2-label">{chart.currency}</figcaption>{/if}
        <ReportPie {chart} />
      </figure>
    {/each}
    {@render totals()}
  </div>
{:else}
  {@render table()}
{/if}

{#if hidden > 0 || notes.length > 0}
  <div class="v2-pad notes">
    {#if hidden > 0}
      <p>
        The first {count(shown.rows.length)} of {count(data.rows.length)} rows. The saved report shows
        the rest.
      </p>
    {/if}
    {#each notes as note (note)}<p>{note}</p>{/each}
  </div>
{/if}

<style>
  .none {
    margin: 0;
    padding-top: 22px;
    padding-bottom: 22px;
    color: var(--v2-slate);
  }
  .numbers {
    display: flex;
    flex-wrap: wrap;
    gap: 18px 40px;
    padding-top: 12px;
    padding-bottom: 12px;
  }
  .number {
    font-size: 2.25rem;
    font-weight: 660;
    letter-spacing: -0.02em;
    line-height: 1.15;
    overflow-wrap: anywhere;
  }
  .charts {
    max-width: 860px;
  }
  figure {
    margin: 0 0 20px;
  }
  figcaption {
    margin-bottom: 6px;
  }
  h3 {
    margin: 16px 0 4px;
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: grid;
    grid-template-columns: minmax(90px, 190px) minmax(0, 1fr) minmax(70px, auto);
    align-items: center;
    gap: 12px;
    padding: 5px 0;
  }
  .label {
    overflow-wrap: anywhere;
  }
  .track {
    height: 14px;
    border-radius: 3px;
    background: var(--v2-line-soft);
  }
  .track i {
    display: block;
    height: 100%;
    border-radius: 3px;
    background: var(--v2-slate);
  }
  .text {
    font-weight: 600;
    text-align: right;
  }
  .text small {
    display: block;
    font-size: var(--v2-text-xs);
    font-weight: 400;
    color: var(--v2-slate);
  }
  .total {
    margin: 0;
    padding-top: 8px;
    border-top: 1px solid var(--v2-line);
    font-weight: 640;
  }
  .total div {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding: 3px 0;
  }
  dd {
    margin: 0;
  }
  summary {
    display: flex;
    width: fit-content;
    min-height: var(--v2-tap);
    align-items: center;
    color: var(--v2-slate);
    text-decoration: underline;
    cursor: pointer;
  }
  .totals td {
    border-top: 1px solid var(--v2-line);
    font-weight: 640;
  }
  .notes {
    max-width: 720px;
    padding-top: 12px;
  }
  .notes p {
    margin: 0 0 6px;
    font-size: var(--v2-text-sm);
    line-height: 1.5;
    color: var(--v2-slate);
  }
  /* The name and its figure share a line, and the bar takes the full width below. */
  @media (max-width: 768px) {
    li {
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 4px 12px;
      padding: 7px 0;
    }
    /* Room in the corner for an amount, which is wider than a status. */
    .v2-table td[data-m='title'] {
      padding-right: 140px;
    }
    .track {
      grid-row: 2;
      grid-column: 1 / -1;
      height: 10px;
    }
  }
</style>

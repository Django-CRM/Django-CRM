<script lang="ts">
  import { sliceShapes, type PieChart } from '#lib/v2/report-charts.js';

  /** One currency's parts of a whole. The list beside it carries every figure. */
  let { chart }: { chart: PieChart } = $props();

  let shapes = $derived(sliceShapes(chart.slices));
  let on: number | null = $state(null);
  const fill = (color: number | null) =>
    color === null ? 'var(--v2-control)' : `var(--v2-chart-${color + 1})`;
</script>

<div class="pie">
  {#if shapes.some(Boolean)}
    <svg viewBox="-1.04 -1.04 2.08 2.08" aria-hidden="true">
      {#each shapes as shape, i (i)}
        {#if shape}
          <path
            d={shape}
            class:dim={on !== null && on !== i}
            style="fill:{fill(chart.slices[i].color)}"
            onpointerenter={() => (on = i)}
            onpointerleave={() => (on = null)}
          />
        {/if}
      {/each}
    </svg>
  {/if}
  <ul>
    {#each chart.slices as slice, i (i)}
      <li
        class:dim={on !== null && on !== i}
        onpointerenter={() => (on = i)}
        onpointerleave={() => (on = null)}
      >
        <i style="background:{slice.share === null ? 'transparent' : fill(slice.color)}"></i>
        <span>{slice.label}</span>
        <b class="v2-num">{slice.text}</b>
        <span class="percent v2-num">{slice.percent}</span>
      </li>
    {/each}
  </ul>
</div>
{#if chart.below}
  <p class="v2-hint">An amount below zero is listed but is not a slice.</p>
{/if}

<style>
  .pie {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 16px 28px;
  }
  svg {
    flex: none;
    width: 180px;
    height: 180px;
    margin-inline: auto;
  }
  path {
    stroke: var(--v2-card);
    stroke-width: 0.022;
    stroke-linejoin: round;
  }
  .dim {
    opacity: 0.45;
  }
  ul {
    flex: 1 1 230px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: grid;
    grid-template-columns: 12px minmax(0, 1fr) auto minmax(44px, auto);
    align-items: center;
    gap: 8px;
    padding: 5px 0;
  }
  li span {
    overflow-wrap: anywhere;
  }
  i {
    width: 10px;
    height: 10px;
    border-radius: 3px;
  }
  .percent {
    color: var(--v2-slate);
    text-align: right;
  }
</style>

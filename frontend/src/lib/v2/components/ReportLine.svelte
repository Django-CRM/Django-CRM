<script lang="ts">
  import { linePath, monthLabel, ticks, type LineChart } from '#lib/v2/report-charts.js';
  import { figureText, type Measure } from '#lib/v2/custom-reports.js';

  /** One currency's lines over the months. The figures are in the table beside it. */
  let { chart, measure, label }: { chart: LineChart; measure: Measure; label: string } = $props();

  const HEIGHT = 220;
  const TOP = 10;
  const BOTTOM = 26;
  // The server does not know the width; this is drawn until the page does.
  let width = $state(640);
  let at: number | null = $state(null);

  const short = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 });
  let steps = $derived(
    ticks(
      chart.series.flatMap((s) => s.values),
      measure === 'count'
    )
  );
  let left = $derived(Math.max(...steps.map((t) => short.format(t).length)) * 7 + 12);
  let last = $derived(chart.months.length - 1);
  const x = (i: number) =>
    last === 0 ? (left + width - 12) / 2 : left + ((width - 12 - left) * i) / last;
  const y = (value: number) => {
    const [low, high] = [steps[0], steps[steps.length - 1]];
    return TOP + ((HEIGHT - TOP - BOTTOM) * (high - value)) / (high - low);
  };
  // As many month names as fit without touching, counted back from the last.
  let every = $derived(
    Math.max(1, Math.ceil(chart.months.length / Math.max(1, (width - left) / 76)))
  );
  let points = $derived(
    chart.series.map((s) => s.values.map((v, i) => (v === null ? null : { x: x(i), y: y(v) })))
  );

  function follow(e: PointerEvent & { currentTarget: SVGSVGElement }) {
    const along = e.clientX - e.currentTarget.getBoundingClientRect().left;
    const near = last === 0 ? 0 : Math.round(((along - left) / (width - 12 - left)) * last);
    at = Math.min(last, Math.max(0, near));
  }
</script>

<div class="line" bind:clientWidth={width}>
  <svg
    {width}
    height={HEIGHT}
    viewBox="0 0 {width} {HEIGHT}"
    role="img"
    aria-label="{label}, by month"
    onpointermove={follow}
    onpointerdown={follow}
    onpointerleave={() => (at = null)}
  >
    {#each steps as step (step)}
      <line class="grid" x1={left} x2={width - 12} y1={y(step)} y2={y(step)} />
      <text class="axis" x={left - 8} y={y(step) + 4} text-anchor="end">{short.format(step)}</text>
    {/each}
    {#each chart.months as month, i (month)}
      {#if (last - i) % every === 0}
        <text
          class="axis"
          x={x(i)}
          y={HEIGHT - 6}
          text-anchor={last === 0 ? 'middle' : i === last ? 'end' : i === 0 ? 'start' : 'middle'}
        >
          {monthLabel(month)}
        </text>
      {/if}
    {/each}
    {#if at !== null}
      <line class="cross" x1={x(at)} x2={x(at)} y1={TOP} y2={HEIGHT - BOTTOM} />
    {/if}
    {#each points as line, s (s)}
      <path class="stroke" d={linePath(line)} style="stroke:var(--v2-chart-{s + 1})" />
      {#each line as point, i (i)}
        <!-- A value with a gap on both sides has no line to be seen by. -->
        {#if point && (i === at || i === last || (!line[i - 1] && !line[i + 1]))}
          <circle cx={point.x} cy={point.y} r="4" style="fill:var(--v2-chart-{s + 1})" />
        {/if}
      {/each}
    {/each}
  </svg>
  {#if at !== null}
    <div class="tip" class:flip={x(at) > width / 2} style="left:{x(at)}px" aria-hidden="true">
      <div class="v2-sub">{monthLabel(chart.months[at])}</div>
      {#each chart.series as series, s (s)}
        <div class="row">
          {#if chart.series.length > 1}
            <i style="background:var(--v2-chart-{s + 1})"></i>
          {/if}
          <b>{series.texts[at]}</b>
          {#if chart.series.length > 1}<span>{series.name}</span>{/if}
        </div>
      {/each}
    </div>
  {/if}
</div>
{#if chart.series.length > 1}
  <ul class="legend">
    {#each chart.series as series, s (s)}
      <li><i style="background:var(--v2-chart-{s + 1})"></i>{series.name}</li>
    {/each}
  </ul>
{/if}
{#if chart.more > 0}
  <p class="v2-hint">
    The {chart.series.length} biggest lines are drawn. {chart.more} more
    {chart.more === 1 ? 'is' : 'are'} in the figures.
  </p>
{/if}
{#if chart.undated > 0}
  <p class="v2-hint">
    {figureText('count', { currency: null, value: String(chart.undated) })}
    {chart.undated === 1 ? 'record has' : 'records have'} no date and {chart.undated === 1
      ? 'is'
      : 'are'} not on the line.
  </p>
{/if}

<style>
  .line {
    position: relative;
    min-width: 0;
  }
  svg {
    display: block;
    /* The drawn width follows the box, so it must not hold the box open. */
    max-width: 100%;
    touch-action: pan-y;
  }
  .grid {
    stroke: var(--v2-line);
  }
  .cross {
    stroke: var(--v2-control);
  }
  .axis {
    font-size: var(--v2-text-xs);
    font-variant-numeric: tabular-nums;
    fill: var(--v2-slate);
  }
  .stroke {
    fill: none;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  circle {
    stroke: var(--v2-card);
    stroke-width: 2;
  }
  .tip {
    position: absolute;
    z-index: 1;
    top: 8px;
    max-width: 60%;
    padding: 8px 10px;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-card);
    box-shadow: var(--v2-shadow-menu);
    pointer-events: none;
    transform: translateX(10px);
  }
  .tip.flip {
    transform: translateX(calc(-100% - 10px));
  }
  .row {
    display: flex;
    align-items: center;
    gap: 7px;
  }
  .row span {
    color: var(--v2-slate);
  }
  i {
    flex: none;
    width: 12px;
    height: 3px;
    border-radius: 2px;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 16px;
    margin: 8px 0 0;
    padding: 0;
    list-style: none;
    font-size: var(--v2-text-sm);
  }
  .legend li {
    display: flex;
    align-items: center;
    gap: 6px;
  }
</style>

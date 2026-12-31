import { describe, expect, it } from 'vitest';
import type { ReportData } from './custom-reports.js';
import {
  MOST,
  lineCharts,
  linePath,
  monthLabel,
  pieCharts,
  sliceShapes,
  ticks
} from './report-charts.js';

type Group = string | null;
const row = (groups: Group[], value: string | null, currency: string | null = null, count = 1) => ({
  groups: groups.map((g) => ({ value: g, label: g ?? 'No date' })),
  currency,
  count,
  value
});
const data = (rows: ReportData['rows'], over: Partial<ReportData> = {}): ReportData => ({
  groups: [{ key: 'created_month', label: 'Month created' }],
  measure: 'count',
  measure_label: 'Count',
  rows,
  totals: [],
  overlapping: false,
  without_amount: 0,
  truncated: false,
  ...over
});

describe('lineCharts', () => {
  it('fills the months between with zero, across a new year', () => {
    const [chart] = lineCharts(data([row(['2026-11'], '4'), row(['2027-02'], '2')]));
    expect(chart.months).toEqual(['2026-11', '2026-12', '2027-01', '2027-02']);
    expect(chart.series).toEqual([
      { name: 'Count', values: [4, 0, 0, 2], texts: ['4', '0', '0', '2'] }
    ]);
    expect(monthLabel(chart.months[2])).toBe('Jan 2027');
  });

  it('leaves a gap where there is nothing to average', () => {
    const rows = [row(['2026-01'], '10.00', 'USD'), row(['2026-03'], '20.00', 'USD')];
    const [chart] = lineCharts(data(rows, { measure: 'average' }));
    expect(chart.series[0].values).toEqual([10, null, 20]);
    expect(chart.series[0].texts[1]).toBe('None');
  });

  it('keeps currencies apart', () => {
    const rows = [row(['2026-01'], '10.00', 'USD'), row(['2026-02'], '900.00', 'INR')];
    expect(lineCharts(data(rows, { measure: 'sum' })).map((c) => [c.currency, c.months])).toEqual([
      ['USD', ['2026-01']],
      ['INR', ['2026-02']]
    ]);
  });

  it('draws the biggest lines and says how many are left', () => {
    const rows = Array.from({ length: 7 }, (_, i) => row(['2026-01', `P${i}`], String(i + 1)));
    const [chart] = lineCharts(data(rows));
    expect(chart.series.map((s) => s.name)).toEqual(['P6', 'P5', 'P4', 'P3', 'P2']);
    expect(chart.more).toBe(7 - MOST);
  });

  it('counts the records with no date, and has no months when none has one', () => {
    const [chart] = lineCharts(data([row(['2026-01'], '1'), row([null], '3', null, 3)]));
    expect([chart.months.length, chart.undated]).toEqual([1, 3]);
    expect(lineCharts(data([row([null], '3', null, 3)]))[0].months).toEqual([]);
  });

  it('does not stretch over centuries for one wrong date', () => {
    const rows = [row(['0202-01'], '1'), row(['2026-01'], '1'), row(['2026-03'], '1')];
    expect(lineCharts(data(rows))[0].months).toEqual(['0202-01', '2026-01', '2026-03']);
  });
});

describe('ticks', () => {
  it('are round, start at zero and reach the top', () => {
    expect(ticks([3, 870], false)).toEqual([0, 500, 1000]);
    expect(ticks([4200, null], false)).toEqual([0, 2000, 4000, 6000]);
  });
  it('are whole for a count, and never empty', () => {
    expect(ticks([1, 2], true)).toEqual([0, 1, 2]);
    expect(ticks([0], true)).toEqual([0, 1]);
    expect(ticks([], true)).toEqual([0, 1]);
  });
  it('go below zero when the amounts do', () => {
    expect(ticks([-50, 100], false)).toEqual([-50, 0, 50, 100]);
  });
});

describe('linePath', () => {
  it('breaks at a gap', () => {
    const at = (x: number) => ({ x, y: 1 });
    expect(linePath([at(0), at(1), null, at(3)])).toBe('M0.0 1.0L1.0 1.0M3.0 1.0');
  });
});

describe('pieCharts', () => {
  const pie = (values: (string | null)[], over = {}) =>
    pieCharts(
      data(
        values.map((v, i) => row([`G${i}`], v)),
        over
      )
    )[0];

  it('puts the biggest first and gives each its share', () => {
    expect(pie(['1', '3']).slices).toEqual([
      { label: 'G1', text: '3', share: 0.75, percent: '75%', color: 0 },
      { label: 'G0', text: '1', share: 0.25, percent: '25%', color: 1 }
    ]);
  });

  it('gathers the small ones, but never a single one', () => {
    expect(pie(['9', '8', '7', '6', '5', '4']).slices.map((s) => s.label)).not.toContain(
      'The other 1'
    );
    const { slices } = pie(['9', '8', '7', '6', '5', '4', '1']);
    expect(slices.at(-1)).toMatchObject({ label: 'The other 2', text: '5', color: null });
    expect(slices.reduce((sum, s) => sum + (s.share ?? 0), 0)).toBeCloseTo(1);
  });

  it('lists an amount below zero without drawing it', () => {
    const chart = pie(['3', '-2', '0', null]);
    expect(chart.slices.map((s) => [s.label, s.share])).toEqual([
      ['G0', 1],
      ['G1', null]
    ]);
    expect(chart.below).toBe(true);
  });

  it('does not call a sliver nothing', () => {
    expect(pie(['999', '1']).slices[1].percent).toBe('under 1%');
  });
});

describe('sliceShapes', () => {
  it('draws a slice for each share, a whole circle among them', () => {
    const slice = (share: number | null) => ({ label: '', text: '', percent: '', color: 0, share });
    expect(sliceShapes([slice(null)])).toEqual([null]);
    const [whole] = sliceShapes([slice(1)]);
    expect(whole?.match(/A/g)).toHaveLength(4);
    expect(whole).toContain('0.0000 1.0000');
  });
});

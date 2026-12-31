/**
 * What a line chart and a pie chart of a report draw (#782). The bar chart is
 * `charts` in `./custom-reports.js`. As there, each currency gets a chart of
 * its own.
 */
import { figureText, type ReportData } from './custom-reports.js';

type Row = ReportData['rows'][number];

/** Lines or slices drawn at most. The colors are told apart up to here. */
export const MOST = 5;
/** Beyond ten years, one wrong date would flatten the rest, so gaps close up. */
const LONGEST = 120;

const byCurrency = (rows: Row[]) => {
  const parts = new Map<string | null, Row[]>();
  for (const row of rows) parts.set(row.currency, [...(parts.get(row.currency) ?? []), row]);
  return [...parts];
};

/* ── line ───────────────────────────────────────────────────────────────── */

export type LineChart = {
  currency: string | null;
  months: string[];
  /** `null` where there is nothing to average. */
  series: { name: string; values: (number | null)[]; texts: string[] }[];
  /** Lines left out because there are more than `MOST`. */
  more: number;
  /** Records with no date, which have no place on the line. */
  undated: number;
};

const monthIndex = (key: string) => {
  const [year, month] = key.split('-').map(Number);
  return year * 12 + month - 1;
};
const monthKey = (index: number) =>
  `${String(Math.floor(index / 12)).padStart(4, '0')}-${String((index % 12) + 1).padStart(2, '0')}`;
export const monthLabel = (key: string) => {
  const names = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
  return `${names[monthIndex(key) % 12]} ${key.split('-')[0]}`;
};

/** Every month from the first to the last, the empty ones too. */
function monthsOf(rows: Row[]): string[] {
  const found = [...new Set(rows.map((r) => r.groups[0].value ?? ''))].sort();
  if (found.length === 0) return [];
  const [from, to] = [monthIndex(found[0]), monthIndex(found[found.length - 1])];
  if (to - from >= LONGEST) return found;
  return Array.from({ length: to - from + 1 }, (_, i) => monthKey(from + i));
}

export function lineCharts(data: ReportData): LineChart[] {
  return byCurrency(data.rows).map(([currency, rows]) => {
    const dated = rows.filter((r) => r.groups[0].value !== null);
    const months = monthsOf(dated);
    const lines = new Map<string, Row[]>();
    for (const row of dated) {
      const key = `${row.groups[1]?.value}`;
      lines.set(key, [...(lines.get(key) ?? []), row]);
    }
    const size = (part: Row[]) => part.reduce((sum, r) => sum + Math.abs(Number(r.value ?? 0)), 0);
    const drawn = [...lines.values()].sort((a, b) => size(b) - size(a)).slice(0, MOST);
    return {
      currency,
      months,
      series: drawn.map((part) => {
        const at = new Map(part.map((r) => [r.groups[0].value, r.value]));
        // A month without records adds up to zero, and averages to nothing.
        const empty = data.measure === 'average' ? null : '0';
        const values = months.map((m) => at.get(m) ?? empty);
        return {
          name: part[0].groups[1]?.label ?? data.measure_label,
          values: values.map((v) => (v === null ? null : Number(v))),
          texts: values.map((value) => figureText(data.measure, { currency, value }))
        };
      }),
      more: Math.max(0, lines.size - MOST),
      undated: rows.filter((r) => r.groups[0].value === null).reduce((n, r) => n + r.count, 0)
    };
  });
}

/** Round numbers for the value axis, zero always among them. */
export function ticks(values: (number | null)[], whole: boolean): number[] {
  const known = values.filter((v) => v !== null);
  const low = Math.min(0, ...known);
  const high = Math.max(0, ...known);
  if (low === high) return [0, 1];
  const rough = (high - low) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  let step = power * ([1, 2, 5, 10].find((n) => n * power >= rough) ?? 10);
  if (whole) step = Math.max(1, Math.round(step));
  const from = Math.floor(low / step);
  const to = Math.ceil(high / step);
  return Array.from({ length: to - from + 1 }, (_, i) => Number(((from + i) * step).toFixed(6)));
}

/** A line through the months that have a value, broken where one has none. */
export function linePath(points: ({ x: number; y: number } | null)[]): string {
  return points
    .map((p, i) =>
      p ? `${i > 0 && points[i - 1] ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}` : ''
    )
    .join('');
}

/* ── pie ────────────────────────────────────────────────────────────────── */

export type Slice = {
  label: string;
  text: string;
  /** Its part of the whole, 0 to 1, or null when it cannot be a slice. */
  share: number | null;
  /** "12%", or empty with no share. */
  percent: string;
  /** Its color, 0 to `MOST` - 1, or null for the gray of the rest. */
  color: number | null;
};
export type PieChart = { currency: string | null; slices: Slice[]; below: boolean };

const percent = (share: number) =>
  share > 0 && share < 0.01 ? 'under 1%' : `${Math.round(share * 100)}%`;

/** The biggest groups, then the rest as one. An amount below zero is no part of a whole. */
export function pieCharts(data: ReportData): PieChart[] {
  return byCurrency(data.rows).map(([currency, rows]) => {
    const value = (r: Row) => Number(r.value ?? 0);
    const text = (n: number) => figureText(data.measure, { currency, value: String(n) });
    const parts = rows.filter((r) => value(r) > 0).sort((a, b) => value(b) - value(a));
    const whole = parts.reduce((sum, r) => sum + value(r), 0);
    // A last group on its own is named, not gathered.
    const kept = parts.length > MOST + 1 ? MOST : parts.length;
    const slices: Slice[] = parts.slice(0, kept).map((r, i) => ({
      label: r.groups[0].label,
      text: text(value(r)),
      share: value(r) / whole,
      percent: percent(value(r) / whole),
      color: i < MOST ? i : null
    }));
    const rest = parts.slice(kept);
    if (rest.length > 0) {
      const sum = rest.reduce((n, r) => n + value(r), 0);
      slices.push({
        label: `The other ${rest.length}`,
        text: text(sum),
        share: sum / whole,
        percent: percent(sum / whole),
        color: null
      });
    }
    const below = rows.filter((r) => value(r) < 0);
    for (const r of below) {
      slices.push({
        label: r.groups[0].label,
        text: text(value(r)),
        share: null,
        percent: '',
        color: null
      });
    }
    return { currency, slices, below: below.length > 0 };
  });
}

/** The outline of each slice on a circle of radius 1, from the top, clockwise. */
export function sliceShapes(slices: Slice[], hole = 0.58): (string | null)[] {
  let at = 0;
  return slices.map(({ share }) => {
    if (!share) return null;
    const from = at;
    at += share;
    const spot = (turn: number, radius: number) => {
      const angle = turn * 2 * Math.PI - Math.PI / 2;
      return `${(Math.cos(angle) * radius).toFixed(4)} ${(Math.sin(angle) * radius).toFixed(4)}`;
    };
    // An arc cannot end where it starts, so each is drawn as two halves.
    const arc = (r: number, a: number, b: number, sweep: 0 | 1) =>
      `A${r} ${r} 0 0 ${sweep} ${spot((a + b) / 2, r)}A${r} ${r} 0 0 ${sweep} ${spot(b, r)}`;
    return `M${spot(from, 1)}${arc(1, from, at, 1)}L${spot(at, hole)}${arc(hole, at, from, 0)}Z`;
  });
}

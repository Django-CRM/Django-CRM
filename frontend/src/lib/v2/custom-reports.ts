/**
 * Custom reports (#782): what `/reports` and its builder work out in the
 * browser. The API is `/api/reports/`; `#lib/server/v2/custom-reports.js`
 * calls it. (`#lib/server/v2/reports.js` is the fixed receivables page.)
 *
 * The builder lives in the URL. The report's own settings are the parameters
 * in `BUILDER_KEYS`, and every other parameter is a filter spelled as its list
 * page spells it, so `FilterBar` works here unchanged and "Make a report" on a
 * list only has to add `list=` to the query it already has.
 */
import { FILTERS, activeChips, type Descriptor, type Field } from './filters.js';
import { isOn, type ModuleRow } from './modules.js';
import { count, money, plural } from './format.js';
import type { ReadonlyURL, ReadonlyURLSearchParams } from '$app/state';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];
export type ReportList = Schemas['ReportList'];
export type ReportData = Schemas['ReportData'];
export type Measure = Schemas['MeasureEnum'];
export type Display = Schemas['DisplayEnum'];

export type ReportModule =
  'leads' | 'contacts' | 'accounts' | 'opportunities' | 'cases' | 'invoices';

/** None of these may be a filter parameter of any list; a test holds it to that. */
export const BUILDER_KEYS = ['list', 'by', 'then', 'measure', 'figure', 'show'];

export const MEASURES: { key: Measure; label: string }[] = [
  { key: 'count', label: 'Count' },
  { key: 'sum', label: 'Total' },
  { key: 'average', label: 'Average' }
];
export const DISPLAYS: { key: Display; label: string }[] = [
  { key: 'table', label: 'Table' },
  { key: 'bar', label: 'Bar chart' },
  { key: 'line', label: 'Line chart' },
  { key: 'pie', label: 'Pie chart' },
  { key: 'number', label: 'Single number' }
];

/** The filter-bar page each API list is drawn on. */
export const LIST_PAGE: Record<ReportModule, string> = {
  leads: 'leads',
  contacts: 'contacts',
  accounts: 'accounts',
  opportunities: 'pipeline',
  cases: 'tickets',
  invoices: 'invoices'
};

export const isReportModule = (module: string): module is ReportModule =>
  Object.hasOwn(LIST_PAGE, module);

export type Definition = {
  module: string;
  group_by: string[];
  measure: Measure;
  amount_field: string;
  display: Display;
};

const GOOD_FIRST_GROUPS = ['stage', 'status', 'industry', 'person'];

/** What `display` can be grouped by first. */
export const firstGroups = (list: ReportList, display: Display) =>
  display === 'line' ? list.group_by.filter((g) => g.month) : list.group_by;

/**
 * The report the builder's URL describes, always one the API accepts: a key the
 * list does not have falls back instead of failing. A single number keeps the
 * groupings in the URL, so changing back to a table restores them. A line chart
 * needs a month first, and a pie one grouping and no average.
 */
export function readDefinition(params: ReadonlyURLSearchParams, list: ReportList): Definition {
  const known = list.group_by.map((g) => g.key);
  const display = DISPLAYS.find((d) => d.key === params.get('show'))?.key ?? 'table';
  const asked = MEASURES.find((m) => m.key === params.get('measure'))?.key ?? 'count';
  const counted = list.amounts.length > 0 ? asked : 'count';
  const measure = display === 'pie' && counted === 'average' ? 'sum' : counted;

  const first = firstGroups(list, display);
  const by = [params.get('by'), ...GOOD_FIRST_GROUPS, first[0]?.key].find((k) =>
    first.some((g) => g.key === k)
  );
  const then = params.get('then');
  const group_by = display === 'number' || !by ? [] : [by];
  if (group_by.length > 0 && display !== 'pie' && then && then !== by && known.includes(then))
    group_by.push(then);

  const amount = list.amounts.find((a) => a.key === params.get('figure')) ?? list.amounts[0];
  return {
    module: list.module,
    group_by,
    measure,
    amount_field: measure === 'count' ? '' : (amount?.key ?? ''),
    display
  };
}

/** The builder's own parameters for a report, its filters aside. */
export function builderParams(def: Definition): Record<string, string> {
  const params: Record<string, string> = { list: def.module, show: def.display };
  if (def.group_by[0]) params.by = def.group_by[0];
  if (def.group_by[1]) params.then = def.group_by[1];
  if (def.measure !== 'count') {
    params.measure = def.measure;
    params.figure = def.amount_field;
  }
  return params;
}

const lower = (label: string) => (label === 'Assigned to' ? 'person' : label.toLowerCase());

/** "Deals by stage and person", "Average amount of deals by source". */
export function describeReport(def: Definition, list: ReportList): string {
  const groups = def.group_by.map((k) => lower(list.group_by.find((g) => g.key === k)?.label ?? k));
  const amount = list.amounts.find((a) => a.key === def.amount_field)?.label.toLowerCase();
  const what =
    def.measure === 'count'
      ? def.display === 'number'
        ? `Number of ${list.label.toLowerCase()}`
        : list.label
      : `${def.measure === 'sum' ? 'Total' : 'Average'} ${amount === 'total' ? 'amount' : amount} of ${list.label.toLowerCase()}`;
  return groups.length > 0 ? `${what} by ${groups.join(' and ')}` : what;
}

/* ── starting points and fixed reports ──────────────────────────────────── */

/** Three ready-made questions, from the lists this org has. Leads count the won ones too. */
export function startingPoints(lists: ReportList[]) {
  const offers: [ReportModule, string, Display][] = [
    ['opportunities', 'stage', 'bar'],
    ['leads', 'source', 'bar'],
    ['cases', 'person', 'table'],
    ['invoices', 'status', 'table'],
    ['contacts', 'person', 'table'],
    ['accounts', 'industry', 'bar']
  ];
  return offers
    .flatMap(([module, by, display]) => {
      const list = lists.find((l) => l.module === module);
      if (!list?.group_by.some((g) => g.key === by)) return [];
      const def: Definition = {
        module,
        group_by: [by],
        measure: 'count',
        amount_field: '',
        display
      };
      const title = describeReport(def, list);
      return {
        // The ticket queue leaves closed tickets out until asked.
        title: module === 'cases' ? `Open ${title.toLowerCase()}` : title,
        href: `/reports/new?${new URLSearchParams({
          ...builderParams(def),
          ...(module === 'leads' && { converted: 'true' })
        })}`
      };
    })
    .slice(0, 3);
}

/** The reports that come built in. `admin`: the API answers only an admin. */
const FIXED_REPORTS = [
  {
    module: 'deals',
    href: '/pipeline/forecast',
    title: 'Forecast',
    body: 'What open deals should bring in, month by month.'
  },
  {
    module: 'leads',
    href: '/leads/outcomes',
    title: 'Lead outcomes',
    body: 'Who turns leads into wins, and how long it takes.'
  },
  {
    module: 'leads',
    href: '/leads/response-times',
    title: 'Lead response time',
    body: 'How quickly new leads get a first answer.'
  },
  {
    module: 'tickets',
    href: '/tickets/analytics',
    title: 'Ticket analytics',
    body: 'First replies, resolution times and missed deadlines.',
    admin: true
  },
  {
    module: 'invoices',
    href: '/invoices/reports',
    title: 'Receivables',
    body: 'What is owed to you, and how late it is.',
    admin: true
  },
  {
    module: 'timesheet',
    href: '/timesheet/report',
    title: 'Time report',
    body: 'Hours logged, by person and by record.'
  }
];

export function fixedReports(modules: ModuleRow[] | null | undefined, isAdmin: boolean) {
  return FIXED_REPORTS.filter((r) => isOn(modules, r.module) && (isAdmin || !r.admin));
}

/* ── carrying a list's filters into the builder ─────────────────────────── */

const NOT_FILTERS = ['view', 'sort', 'limit', 'offset', 'page', ...BUILDER_KEYS];

/**
 * "Make a report" on a list: the builder, holding the filters on screen.
 *
 * @param only the filters the current view applies, when it applies fewer than
 *   the URL may hold (the pipeline board)
 * @param extra filters the view applies without showing them in its URL
 */
export function makeReportHref(
  module: ReportModule,
  params: ReadonlyURLSearchParams,
  { only, extra = {} }: { only?: string[]; extra?: Record<string, string | null | undefined> } = {}
) {
  const query = new URLSearchParams({ list: module });
  for (const [key, value] of params) {
    if (NOT_FILTERS.includes(key) || !value) continue;
    if (only && !only.includes(key)) continue;
    query.append(key, value);
  }
  for (const [key, value] of Object.entries(extra)) if (value) query.set(key, value);
  return `/reports/new?${query}`;
}

/* ── filters ────────────────────────────────────────────────────────────── */

const YES = { type: 'select', options: ['true'], labelFor: () => 'Yes' };

/** Filters a list takes from its presets or its own controls, not its filter form. */
const EXTRA_FIELDS: Field[] = [
  { key: 'search', label: 'Search', type: 'text' },
  { key: 'open', label: 'Open deals only', ...YES },
  { key: 'rotten', label: 'Stalled only', ...YES },
  { key: 'converted', label: 'Include converted leads', ...YES },
  { key: 'unanswered', label: 'Unanswered only', ...YES },
  {
    key: 'rating',
    label: 'Rating',
    type: 'select',
    options: ['HOT', 'WARM', 'COLD'],
    labelFor: (v) => v.charAt(0) + v.slice(1).toLowerCase()
  },
  { key: 'name', label: 'Name', type: 'text' },
  { key: 'email', label: 'Email', type: 'text' },
  { key: 'phone', label: 'Phone', type: 'text' }
];

/**
 * The list's own filter descriptor, plus a control and a chip for each filter
 * the URL holds that the list page shows somewhere other than its filter bar.
 * Without them a report could be narrowed by something nobody can see.
 */
export function reportDescriptor(
  module: ReportModule,
  params: ReadonlyURLSearchParams,
  pipelines: { id: string; name: string }[] = []
): Descriptor {
  const base = FILTERS[LIST_PAGE[module]];
  const extras = EXTRA_FIELDS.filter((f) => params.has(f.key));
  if (module === 'opportunities' && (pipelines.length > 1 || params.has('pipeline'))) {
    extras.unshift({
      key: 'pipeline',
      label: 'Pipeline',
      type: 'select',
      options: pipelines.map((p) => p.id),
      labelFor: (id) => pipelines.find((p) => p.id === id)?.name ?? id
    });
  }
  return {
    // Sorting means nothing to a report.
    presets: base.presets
      .filter((p) => !p.params.sort)
      .map((p) => (module === 'cases' && p.key === 'open' ? { ...p, label: 'Open tickets' } : p)),
    fields: [...base.fields, ...extras]
  };
}

export type FilterOptions = {
  people: { id: string; name: string }[];
  tags: { id: string; name: string }[];
  accounts: { id: string; name: string }[];
  sources: { id: string; name: string }[];
  stages: { id: string; name: string }[];
  pipelines: { id: string; name: string }[];
};

/** A saved report's filters in words, for its own page. */
export function filterWords(
  module: ReportModule,
  url: ReadonlyURL,
  filters: Record<string, string[]>,
  options: FilterOptions
): { label: string; value: string }[] {
  const descriptor = reportDescriptor(module, url.searchParams, options.pipelines);
  const words = activeChips(descriptor, url, options).map(({ label, value }) => ({ label, value }));
  if (filters.is_active?.[0] === 'true') words.unshift({ label: 'Active', value: 'Yes' });
  return words;
}

/* ── figures ────────────────────────────────────────────────────────────── */

type Figure = { currency: string | null; value: string | null };

export function figureText(measure: Measure, { currency, value }: Figure): string {
  if (value === null) return 'None';
  return measure === 'count' ? count(value) : money(value, currency ?? undefined);
}

/** Rows by key, first seen first. (`Map.groupBy` is missing from older phones.) */
function grouped<T>(rows: T[], keyOf: (row: T) => string | null) {
  const groups = new Map<string | null, T[]>();
  for (const row of rows) {
    const key = keyOf(row);
    groups.set(key, [...(groups.get(key) ?? []), row]);
  }
  return groups;
}

type Bar = { label: string; text: string; count: number; width: number };
export type Chart = {
  currency: string | null;
  sections: { heading: string | null; bars: Bar[] }[];
};

/**
 * A bar chart per currency, because lengths in two currencies cannot be
 * compared. With two groupings the first becomes headings, in the order the
 * figures arrived.
 */
export function charts(data: ReportData): Chart[] {
  const byCurrency = grouped(data.rows, (r) => r.currency);
  return [...byCurrency].map(([currency, rows]) => {
    const longest = Math.max(...rows.map((r) => Number(r.value ?? 0)), 0);
    const bar = (row: (typeof rows)[number]): Bar => {
      const value = Number(row.value ?? 0);
      return {
        label: row.groups.at(-1)?.label ?? '',
        text: figureText(data.measure, row),
        count: row.count,
        width: longest > 0 && value > 0 ? Math.max(1, Math.round((value / longest) * 100)) : 0
      };
    };
    const two = data.groups.length > 1;
    const sections = grouped(rows, (r) => (two ? `${r.groups[0].value}` : ''));
    return {
      currency,
      sections: [...sections.values()].map((part) => ({
        heading: two ? part[0].groups[0].label : null,
        bars: part.map(bar)
      }))
    };
  });
}

/** Who sees a report or a dashboard, in words. */
export const whoSees = (r: { is_shared: boolean; is_mine: boolean; owner_name: string }) =>
  !r.is_shared
    ? 'Only you'
    : r.is_mine
      ? 'Shared by you'
      : `Shared${r.owner_name ? ` by ${r.owner_name}` : ''}`;

/** Whether a report leaves out converted leads, which the leads list hides. */
export const leavesOutConverted = (module: string, converted: string | null | undefined) =>
  module === 'leads' && converted !== 'true';

/** What a reader has to know before trusting the figures, in plain sentences. */
export function figureNotes(data: ReportData, convertedLeft: boolean): string[] {
  const notes = [];
  if (data.overlapping && data.rows.length > 0) {
    const keys = data.groups.map((g) => g.key);
    const many = [keys.includes('person') && 'person', keys.includes('tag') && 'tag'].filter(
      Boolean
    );
    notes.push(
      `A record with more than one ${many.join(' or ') || 'group'} counts under each, so the rows can add up to more than the total. The total counts every record once.`
    );
  }
  if (data.without_amount > 0) {
    const one = data.without_amount === 1;
    notes.push(
      `${count(data.without_amount)} ${one ? 'record has' : 'records have'} no amount and ${one ? 'is' : 'are'} left out.`
    );
  }
  if (data.truncated) {
    notes.push(
      `Only ${count(data.rows.length)} ${plural(data.rows.length, 'row is', 'rows are')} shown. The CSV of a saved report has every row.`
    );
  }
  if (convertedLeft) {
    notes.push('Converted leads are not counted.');
  }
  return notes;
}

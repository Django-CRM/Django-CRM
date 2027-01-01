import { describe, expect, it } from 'vitest';
import { FILTERS, fieldKeys } from './filters.js';
import { MODULE_KEYS, type ModuleRow } from './modules.js';
import {
  BUILDER_KEYS,
  LIST_PAGE,
  builderParams,
  charts,
  describeReport,
  figureNotes,
  figureText,
  filterWords,
  fixedReports,
  leavesOutConverted,
  makeReportHref,
  readDefinition,
  reportDescriptor,
  startingPoints,
  type ReportData,
  type ReportList
} from './custom-reports.js';

const list = (
  module: string,
  label: string,
  keys: string[],
  amounts: string[] = []
): ReportList => ({
  module,
  label,
  group_by: keys.map((key) => ({
    key,
    label: key === 'person' ? 'Assigned to' : key[0].toUpperCase() + key.slice(1),
    overlapping: key === 'person',
    month: key.endsWith('_month')
  })),
  amounts: amounts.map((key) => ({ key, label: 'Amount' }))
});
const DEALS = list('opportunities', 'Deals', ['person', 'stage', 'source'], ['amount']);
const LEADS = list('leads', 'Leads', ['person', 'status', 'source'], ['opportunity_amount']);
const TICKETS = list('cases', 'Tickets', ['person', 'status']);
const read = (qs: string, on = DEALS) => readDefinition(new URLSearchParams(qs), on);

const rows = (off: string[]): ModuleRow[] =>
  MODULE_KEYS.map((key) => ({ key, available: !off.includes(key) }) as ModuleRow);

const figures = (over: Partial<ReportData>): ReportData => ({
  groups: [{ key: 'stage', label: 'Stage' }],
  measure: 'count',
  measure_label: 'Count',
  rows: [],
  totals: [],
  overlapping: false,
  without_amount: 0,
  truncated: false,
  ...over
});
const row = (labels: string[], value: string | null, currency: string | null = null) => ({
  groups: labels.map((label) => ({ value: label, label })),
  currency,
  count: 1,
  value
});

describe('the builder URL', () => {
  it('shares no parameter with any list filter', () => {
    for (const page of Object.values(LIST_PAGE)) {
      const taken = [...fieldKeys(FILTERS[page]), ...FILTERS[page].fields.map((f) => f.key)];
      expect(taken.filter((k) => BUILDER_KEYS.includes(k))).toEqual([]);
    }
  });

  it('starts from a grouping the list has', () => {
    expect(read('')).toEqual({
      module: 'opportunities',
      group_by: ['stage'],
      measure: 'count',
      amount_field: '',
      display: 'table'
    });
    expect(read('', TICKETS).group_by).toEqual(['status']);
  });

  it('reads two groupings, and never the same one twice', () => {
    expect(read('by=person&then=stage').group_by).toEqual(['person', 'stage']);
    expect(read('by=person&then=person').group_by).toEqual(['person']);
    expect(read('by=nonsense&then=nonsense').group_by).toEqual(['stage']);
  });

  it('groups a single number by nothing', () => {
    expect(read('by=person&then=stage&show=number').group_by).toEqual([]);
  });

  it('gives an amount to a sum and none to a count', () => {
    expect(read('measure=sum')).toMatchObject({ measure: 'sum', amount_field: 'amount' });
    expect(read('measure=count&figure=amount').amount_field).toBe('');
    // Tickets have no amounts, so a sum left over from another list is a count.
    expect(read('measure=sum', TICKETS)).toMatchObject({ measure: 'count', amount_field: '' });
  });

  it('draws a line by month, whatever it was grouped by', () => {
    const on = list('cases', 'Tickets', ['person', 'created_month', 'closed_month']);
    expect(read('show=line&by=person&then=person', on).group_by).toEqual([
      'created_month',
      'person'
    ]);
    expect(read('show=line&by=closed_month', on).group_by).toEqual(['closed_month']);
  });

  it('gives a pie one grouping, and a total instead of an average', () => {
    expect(read('show=pie&by=person&then=stage&measure=average')).toMatchObject({
      group_by: ['person'],
      measure: 'sum',
      amount_field: 'amount'
    });
  });

  it('survives a round trip', () => {
    for (const qs of [
      'by=person&then=stage&show=bar',
      'measure=average',
      'show=number&measure=sum'
    ]) {
      const def = read(qs);
      expect(readDefinition(new URLSearchParams(builderParams(def)), DEALS)).toEqual(def);
    }
  });
});

describe('describeReport', () => {
  it('says what is counted and how it is grouped', () => {
    expect(describeReport(read('by=stage&then=person'), DEALS)).toBe('Deals by stage and person');
    expect(describeReport(read('measure=average&by=source'), DEALS)).toBe(
      'Average amount of deals by source'
    );
    expect(describeReport(read('show=number'), DEALS)).toBe('Number of deals');
  });
});

describe('starting points', () => {
  it('are for the lists that are on, three at most', () => {
    const contacts = list('contacts', 'Contacts', ['person']);
    expect(startingPoints([LEADS, contacts, DEALS, TICKETS]).map((s) => s.title)).toEqual([
      'Deals by stage',
      'Leads by source',
      'Open tickets by person'
    ]);
    expect(startingPoints([contacts]).map((s) => s.title)).toEqual(['Contacts by person']);
  });

  it('count converted leads by source, or no source would look any good', () => {
    const [leads] = startingPoints([LEADS]);
    expect(new URL(leads.href, 'http://t').searchParams.get('converted')).toBe('true');
    expect(startingPoints([DEALS])[0].href).not.toContain('converted');
  });

  it('open the builder on that report', () => {
    const [first] = startingPoints([DEALS]);
    const params = new URL(first.href, 'http://t').searchParams;
    expect(readDefinition(params, DEALS)).toMatchObject({ group_by: ['stage'], display: 'bar' });
  });
});

describe('fixedReports', () => {
  const hrefs = (off: string[], admin: boolean) =>
    fixedReports(rows(off), admin).map((r) => r.href);

  it('shows an admin all of them', () => {
    expect(hrefs([], true)).toHaveLength(6);
  });
  it('hides from a member the ones only an admin can open', () => {
    expect(hrefs([], false)).toEqual([
      '/pipeline/forecast',
      '/leads/outcomes',
      '/leads/response-times',
      '/timesheet/report'
    ]);
  });
  it('hides those of a module that is off', () => {
    expect(hrefs(['leads', 'tickets', 'invoices'], true)).toEqual([
      '/pipeline/forecast',
      '/timesheet/report'
    ]);
  });
});

describe('makeReportHref', () => {
  const params = new URLSearchParams(
    'assigned_to=a&assigned_to=b&stage=WON&view=board&sort=score&limit=50'
  );

  it('carries every filter, and nothing that is not one', () => {
    expect(makeReportHref('opportunities', params)).toBe(
      '/reports/new?list=opportunities&assigned_to=a&assigned_to=b&stage=WON'
    );
  });
  it('takes only what the board applies, and states what it assumes', () => {
    expect(
      makeReportHref('opportunities', params, {
        only: ['assigned_to'],
        extra: { open: 'true', pipeline: null }
      })
    ).toBe('/reports/new?list=opportunities&assigned_to=a&assigned_to=b&open=true');
  });
});

describe('reportDescriptor', () => {
  const keys = (qs: string, pipelines?: { id: string; name: string }[]) =>
    reportDescriptor('opportunities', new URLSearchParams(qs), pipelines).fields.map((f) => f.key);

  it('is the list’s own filters', () => {
    expect(keys('')).toEqual(FILTERS.pipeline.fields.map((f) => f.key));
  });
  it('adds a control for a filter the list shows elsewhere', () => {
    expect(keys('search=acme&rotten=true')).toEqual(expect.arrayContaining(['search', 'rotten']));
  });
  it('offers the pipeline once there is a choice', () => {
    const two = [
      { id: '1', name: 'Sales' },
      { id: '2', name: 'Partners' }
    ];
    expect(keys('', two)).toContain('pipeline');
    expect(keys('', two.slice(0, 1))).not.toContain('pipeline');
  });
});

describe('converted leads', () => {
  it('are a removable filter once asked for, on leads only', () => {
    const params = new URLSearchParams('converted=true');
    const field = reportDescriptor('leads', params).fields.at(-1);
    expect(field).toMatchObject({ key: 'converted', label: 'Include converted leads' });
  });
  it('are said to be left out only when they are', () => {
    expect(leavesOutConverted('leads', null)).toBe(true);
    expect(leavesOutConverted('leads', 'true')).toBe(false);
    expect(leavesOutConverted('cases', null)).toBe(false);
  });
});

describe('filterWords', () => {
  const none = { people: [], tags: [], accounts: [], sources: [], stages: [], pipelines: [] };
  it('names people and says when contacts are only the active ones', () => {
    const url = new URL('http://t/reports/1?assigned_to=p1');
    const people = [{ id: 'p1', name: 'Asha' }];
    expect(
      filterWords(
        'contacts',
        url,
        { is_active: ['true'], assigned_to: ['p1'] },
        { ...none, people }
      )
    ).toEqual([
      { label: 'Active', value: 'Yes' },
      { label: 'Owner', value: 'Asha' }
    ]);
  });
});

describe('figures', () => {
  it('prints counts, money and the average of nothing', () => {
    expect(figureText('count', { currency: null, value: '1200' })).toBe('1,200');
    expect(figureText('sum', { currency: 'EUR', value: '1200.50' })).toBe('€1,200.50');
    expect(figureText('average', { currency: 'USD', value: null })).toBe('None');
  });

  it('draws one chart per currency, each to its own scale', () => {
    const data = figures({
      measure: 'sum',
      rows: [row(['A'], '100.00', 'USD'), row(['A'], '9000.00', 'INR'), row(['B'], '50.00', 'USD')]
    });
    const [usd, inr] = charts(data);
    expect(usd.currency).toBe('USD');
    expect(usd.sections[0].bars.map((b) => b.width)).toEqual([100, 50]);
    expect(inr.sections[0].bars.map((b) => b.width)).toEqual([100]);
  });

  it('gathers two groupings under the first, wherever its rows arrived', () => {
    const data = figures({
      groups: [
        { key: 'person', label: 'Assigned to' },
        { key: 'stage', label: 'Stage' }
      ],
      rows: [row(['Asha', 'Won'], '5'), row(['Ben', 'Won'], '3'), row(['Asha', 'Lost'], '1')]
    });
    expect(charts(data)[0].sections.map((s) => [s.heading, s.bars.map((b) => b.label)])).toEqual([
      ['Asha', ['Won', 'Lost']],
      ['Ben', ['Won']]
    ]);
  });

  it('draws no bar for zero, nothing or less', () => {
    const data = figures({ rows: [row(['A'], '0'), row(['B'], null), row(['C'], '-4')] });
    expect(charts(data)[0].sections[0].bars.map((b) => b.width)).toEqual([0, 0, 0]);
  });

  it('explains overlaps, missing amounts, a cut and converted leads, and is quiet otherwise', () => {
    expect(figureNotes(figures({}), false)).toEqual([]);
    const notes = figureNotes(
      figures({
        groups: [{ key: 'person', label: 'Assigned to' }],
        rows: [row(['Asha'], '1')],
        overlapping: true,
        without_amount: 1,
        truncated: true
      }),
      true
    );
    expect(notes[0]).toContain('more than one person');
    expect(notes[1]).toBe('1 record has no amount and is left out.');
    expect(notes[2]).toBe('Only 1 row is shown. The CSV of a saved report has every row.');
    expect(notes[3]).toContain('Converted leads are not counted');
  });

  it('uses plural row wording when more than one row is shown', () => {
    const notes = figureNotes(
      figures({
        rows: [row(['Asha'], '1'), row(['Ben'], '2')],
        truncated: true
      }),
      false
    );
    expect(notes[0]).toBe('Only 2 rows are shown. The CSV of a saved report has every row.');
  });
});

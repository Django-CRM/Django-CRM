import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({ apiRequest: (...a: unknown[]) => apiRequest(...a) }));
let admin = false;
vi.mock('#lib/server/v2/organization.js', () => ({ viewerIsAdmin: () => admin }));
let modules: unknown = null;
vi.mock('#lib/server/v2/modules.js', async (original) => ({
  ...(await original<object>()),
  getModules: async () => ({ modules })
}));

const index = await import('./+page.server.js');
const create = await import('./new/+page.server.js');
const view = await import('./[id]/+page.server.js');
const edit = await import('./[id]/edit/+page.server.js');
const board = await import('./dashboards/[id]/+page.server.js');
const boardNew = await import('./dashboards/new/+page.server.js');
const boardEdit = await import('./dashboards/[id]/edit/+page.server.js');

const ID = '0d6f6f0e-3f1b-4a57-9d0e-0d6f0a5a7c11';
const groups = (...keys: string[]) =>
  keys.map((key) => ({ key, label: key, overlapping: false, month: false }));
const LISTS = [
  {
    module: 'opportunities',
    label: 'Deals',
    group_by: groups('person', 'stage'),
    amounts: [{ key: 'amount', label: 'Amount' }]
  },
  { module: 'contacts', label: 'Contacts', group_by: groups('person'), amounts: [] },
  { module: 'leads', label: 'Leads', group_by: groups('person'), amounts: [] },
  { module: 'cases', label: 'Tickets', group_by: groups('person', 'status'), amounts: [] }
];
const REPORT = {
  id: ID,
  name: 'Won',
  module: 'opportunities',
  filters: { stage: ['WON'] } as Record<string, string[]>,
  group_by: ['person'],
  measure: 'sum',
  amount_field: 'amount',
  display: 'bar',
  is_shared: false,
  owner_name: 'Asha',
  is_mine: true,
  can_delete: true
};
const DASHBOARD = {
  id: ID,
  name: 'Monday',
  reports: [REPORT, { ...REPORT, id: ID.replace('0', '1'), name: 'Lost' }],
  is_shared: true,
  owner_name: 'Asha',
  is_mine: true,
  can_delete: true
};
const FIGURES = { groups: [], rows: [], totals: [], measure: 'count', measure_label: 'Count' };

const refusal = (status: number, body: unknown = {}) =>
  Object.assign(new Error('refused'), { status, body });

/** Answers per "METHOD path"; an Error is thrown. */
function api(over: Record<string, unknown> = {}) {
  const answers: Record<string, unknown> = {
    'GET /reports/': { reports: [REPORT], limit: 100 },
    'GET /reports/options/': { lists: LISTS },
    'GET /reports/dashboards/': { dashboards: [DASHBOARD], limit: 50, report_limit: 12 },
    'POST /reports/dashboards/': DASHBOARD,
    [`GET /reports/dashboards/${ID}/`]: DASHBOARD,
    [`PATCH /reports/dashboards/${ID}/`]: DASHBOARD,
    [`DELETE /reports/dashboards/${ID}/`]: {},
    'POST /reports/preview/': FIGURES,
    'POST /reports/': REPORT,
    [`GET /reports/${ID}/`]: REPORT,
    [`GET /reports/${ID}/data/`]: FIGURES,
    [`PATCH /reports/${ID}/`]: REPORT,
    [`DELETE /reports/${ID}/`]: {},
    ...over
  };
  apiRequest.mockImplementation(async (path: string, options: { method?: string } = {}) => {
    const answer = answers[`${options.method ?? 'GET'} ${path}`];
    if (answer instanceof Error) throw answer;
    return answer ?? {};
  });
}
const sent = (method: string, path: string) =>
  apiRequest.mock.calls.find(([p, o]) => p === path && o?.method === method)?.[1].body;

const event = (path: string, form?: Record<string, string | string[]>) => {
  const url = new URL(path, 'http://t');
  const body = new FormData();
  for (const [k, v] of Object.entries(form ?? {}))
    for (const one of [v].flat()) body.append(k, one);
  return {
    url,
    params: { id: path.match(/\/reports\/(?:dashboards\/)?([^/?]+)/)?.[1] },
    cookies: { get: () => 'token' },
    locals: { user: { email: 'a@example.com' } },
    request: new Request(url, form ? { method: 'POST', body } : {})
  } as any;
};
const run = (fn: unknown, e: unknown) => (fn as (e: unknown) => Promise<any>)(e);

beforeEach(() => {
  apiRequest.mockReset();
  admin = false;
  modules = null;
  api();
});

describe('/reports', () => {
  it('says what each report shows', async () => {
    const data = await run(index.load, event('/reports'));
    expect(data.reports[0].about).toBe('Total amount of deals by person');
    expect(data.starting.map((s: any) => s.title)).toEqual([
      'Deals by stage',
      'Open tickets by person',
      'Contacts by person'
    ]);
  });

  it('offers nothing of a module that is off', async () => {
    api({
      'GET /reports/options/': { lists: LISTS.slice(1, 2) },
      'GET /reports/': { reports: [] }
    });
    modules = [{ key: 'deals', available: false }];
    const data = await run(index.load, event('/reports'));
    expect(data.starting.map((s: any) => s.title)).toEqual(['Contacts by person']);
    expect(data.fixed.map((f: any) => f.href)).not.toContain('/pipeline/forecast');
  });

  it('shows the admin-only built-in reports to an admin alone', async () => {
    const has = async () =>
      (await run(index.load, event('/reports'))).fixed.some(
        (f: any) => f.href === '/invoices/reports'
      );
    expect(await has()).toBe(false);
    admin = true;
    expect(await has()).toBe(true);
  });
});

describe('/reports/new', () => {
  it('previews what the URL asks for', async () => {
    const data = await run(
      create.load,
      event('/reports/new?list=opportunities&by=stage&then=person&stage=WON&measure=sum')
    );
    expect(sent('POST', '/reports/preview/')).toEqual({
      module: 'opportunities',
      group_by: ['stage', 'person'],
      measure: 'sum',
      amount_field: 'amount',
      display: 'table',
      filters: { stage: ['WON'] }
    });
    expect(data.preview.figures).toBe(FIGURES);
  });

  it('counts what the ticket and contact lists show by default', async () => {
    const filtersFor = async (qs: string) => {
      apiRequest.mockClear();
      await run(create.load, event(`/reports/new?${qs}`));
      return sent('POST', '/reports/preview/').filters;
    };
    expect(await filtersFor('list=cases')).toEqual({ status: ['New', 'Assigned', 'Pending'] });
    expect(await filtersFor('list=cases&all=1')).toEqual({});
    expect(await filtersFor('list=contacts')).toEqual({ is_active: ['true'] });
    expect(await filtersFor('list=contacts&inactive=1')).toEqual({});
  });

  it('sends converted for leads, and for no other list', async () => {
    for (const [list, expected] of [
      ['leads', { converted: ['true'] }],
      ['opportunities', {}]
    ]) {
      apiRequest.mockClear();
      await run(create.load, event(`/reports/new?list=${list}&converted=true`));
      expect(sent('POST', '/reports/preview/').filters).toEqual(expected);
    }
  });

  it('answers 404 for a list that is off', async () => {
    await expect(run(create.load, event('/reports/new?list=invoices'))).rejects.toMatchObject({
      status: 404
    });
  });

  it('shows why a preview was refused, and lets a broken API fail', async () => {
    const preview = 'POST /reports/preview/';
    api({ [preview]: refusal(400, { filters: ['amount__gte: enter a number.'] }) });
    const data = await run(create.load, event('/reports/new?list=opportunities'));
    expect(data.preview).toEqual({ figures: null, refused: 'amount__gte: enter a number.' });
    api({ [preview]: refusal(500) });
    await expect(run(create.load, event('/reports/new'))).rejects.toMatchObject({ status: 500 });
  });

  it('saves what was shown and opens it', async () => {
    const e = event('/reports/new?/save&list=opportunities&by=stage&stage=WON', {
      name: ' Won ',
      is_shared: 'true'
    });
    await expect(run(create.actions.save, e)).rejects.toMatchObject({
      status: 303,
      location: `/reports/${ID}`
    });
    expect(sent('POST', '/reports/')).toEqual({
      name: 'Won',
      is_shared: true,
      module: 'opportunities',
      group_by: ['stage'],
      measure: 'count',
      amount_field: '',
      display: 'table',
      filters: { stage: ['WON'] }
    });
  });

  it('stays private unless the box is ticked, and needs a name', async () => {
    await run(create.actions.save, event('/reports/new', { name: 'x' })).catch(() => {});
    expect(sent('POST', '/reports/').is_shared).toBe(false);
    apiRequest.mockClear();
    const out = await run(create.actions.save, event('/reports/new', { name: ' ' }));
    expect(out).toMatchObject({ status: 400, data: { error: 'Give the report a name.' } });
    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('says why a save was refused', async () => {
    api({
      'POST /reports/': refusal(400, { non_field_errors: ['You can save at most 100 reports.'] })
    });
    const out = await run(create.actions.save, event('/reports/new', { name: 'x' }));
    expect(out).toMatchObject({
      status: 400,
      data: { error: 'You can save at most 100 reports.', values: { name: 'x', is_shared: false } }
    });
  });
});

describe('/reports/[id]', () => {
  it('names its filters', async () => {
    const data = await run(view.load, event(`/reports/${ID}`));
    expect(data.filters).toEqual([{ label: 'Stage', value: 'WON' }]);
    expect(data.figures).toBe(FIGURES);
  });

  it('is a 404 for a report that is private, gone, or not an id', async () => {
    api({ [`GET /reports/${ID}/`]: refusal(404) });
    await expect(run(view.load, event(`/reports/${ID}`))).rejects.toMatchObject({ status: 404 });
    apiRequest.mockClear();
    await expect(run(view.load, event('/reports/abc'))).rejects.toMatchObject({ status: 404 });
    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('deletes, and treats one already gone as done', async () => {
    for (const answer of [{}, refusal(404)]) {
      api({ [`DELETE /reports/${ID}/`]: answer });
      await expect(run(view.actions.delete, event(`/reports/${ID}`, {}))).rejects.toMatchObject({
        location: '/reports'
      });
    }
  });

  it('says so when the API refuses the delete', async () => {
    api({ [`DELETE /reports/${ID}/`]: refusal(403, { detail: 'Only its owner or an admin.' }) });
    expect(await run(view.actions.delete, event(`/reports/${ID}`, {}))).toMatchObject({
      status: 403,
      data: { error: 'Only its owner or an admin.' }
    });
  });
});

describe('/reports/[id]/edit', () => {
  const opened = (path: string) => run(edit.load, event(path));

  it('opens on the report as it was saved', async () => {
    const out = await opened(`/reports/${ID}/edit`).catch((e) => e);
    expect(out.status).toBe(307);
    const url = new URL(out.location, 'http://t');
    expect(url.pathname).toBe(`/reports/${ID}/edit`);
    await run(edit.load, event(out.location));
    expect(sent('POST', '/reports/preview/')).toEqual({
      module: 'opportunities',
      group_by: ['person'],
      measure: 'sum',
      amount_field: 'amount',
      display: 'bar',
      filters: { stage: ['WON'] }
    });
  });

  it('refuses anybody but its owner', async () => {
    api({ [`GET /reports/${ID}/`]: { ...REPORT, is_mine: false, is_shared: true } });
    await expect(opened(`/reports/${ID}/edit?list=opportunities`)).rejects.toMatchObject({
      status: 403
    });
  });

  it('keeps the report on its own list', async () => {
    const data = await opened(`/reports/${ID}/edit?list=cases`);
    expect(data.list.module).toBe('opportunities');
  });

  it('keeps a filter it has no control for, in the preview and the save', async () => {
    const filters = { stage: ['WON'], created_at__gte: ['2026-01-01'] };
    api({ [`GET /reports/${ID}/`]: { ...REPORT, filters } });
    const data = await opened(`/reports/${ID}/edit?list=opportunities&stage=LOST`);
    expect(data.kept).toBe(1);
    const wanted = { stage: ['LOST'], created_at__gte: ['2026-01-01'] };
    expect(sent('POST', '/reports/preview/').filters).toEqual(wanted);
    const save = event(`/reports/${ID}/edit?/save&list=opportunities&stage=LOST`, { name: 'x' });
    await expect(run(edit.actions.save, save)).rejects.toMatchObject({
      location: `/reports/${ID}`
    });
    expect(sent('PATCH', `/reports/${ID}/`)).toMatchObject({ filters: wanted, amount_field: '' });
  });

  it('never saves defaults over a report when the settings are missing', async () => {
    const save = event(`/reports/${ID}/edit?/save`, { name: 'x' });
    await expect(run(edit.actions.save, save)).rejects.toMatchObject({ status: 303 });
    expect(sent('PATCH', `/reports/${ID}/`)).toBeUndefined();
  });

  it('says so when the API refuses the change', async () => {
    api({ [`PATCH /reports/${ID}/`]: refusal(403) });
    const save = event(`/reports/${ID}/edit?/save&list=opportunities`, { name: 'x' });
    expect(await run(edit.actions.save, save)).toMatchObject({ status: 403 });
  });
});

describe('dashboards', () => {
  const PATH = `/reports/dashboards/${ID}`;
  const second = DASHBOARD.reports[1].id;

  it('are listed with how many reports they hold and who sees them', async () => {
    const data = await run(index.load, event('/reports'));
    expect(data.dashboards).toEqual([
      { title: 'Monday', href: PATH, body: '2 reports · Shared by you' }
    ]);
  });

  it('show every report, and one that fails does not take the others down', async () => {
    api({
      [`GET /reports/${second}/data/`]: refusal(500),
      [`GET /reports/${ID}/data/`]: FIGURES
    });
    const { boxes } = await run(board.load, event(PATH));
    expect(boxes.map((b: any) => [b.report.name, b.about, !!b.figures])).toEqual([
      ['Won', 'Total amount of deals by person', true],
      ['Lost', 'Total amount of deals by person', false]
    ]);
    expect(boxes[1].refused).toContain('could not be loaded');
  });

  it('send somebody signed out to sign in, not to an empty page', async () => {
    api({ [`GET /reports/${ID}/data/`]: refusal(401) });
    await expect(run(board.load, event(PATH))).rejects.toMatchObject({ status: 401 });
  });

  it('are a 404 when private, gone, or not an id', async () => {
    api({ [`GET /reports/dashboards/${ID}/`]: refusal(404) });
    await expect(run(board.load, event(PATH))).rejects.toMatchObject({ status: 404 });
    await expect(run(board.load, event('/reports/dashboards/abc'))).rejects.toMatchObject({
      status: 404
    });
  });

  it('save the reports in the order given', async () => {
    const form = { name: ' Monday ', report: [second, ID], is_shared: 'true' };
    await expect(
      run(boardNew.actions.save, event('/reports/dashboards/new', form))
    ).rejects.toMatchObject({ location: PATH });
    const body = { name: 'Monday', is_shared: true, reports: [second, ID] };
    expect(sent('POST', '/reports/dashboards/')).toEqual(body);
    await expect(run(boardEdit.actions.save, event(`${PATH}/edit`, form))).rejects.toMatchObject({
      location: PATH
    });
    expect(sent('PATCH', `/reports/dashboards/${ID}/`)).toEqual(body);
  });

  it('say why a save was refused and keep what was chosen', async () => {
    api({
      'POST /reports/dashboards/': refusal(400, { reports: ['Only you can see: Won.'] })
    });
    const out = await run(
      boardNew.actions.save,
      event('/reports/dashboards/new', { name: 'x', report: [ID], is_shared: 'true' })
    );
    expect(out).toMatchObject({
      status: 400,
      data: { error: 'Only you can see: Won.', values: { name: 'x', reports: [ID] } }
    });
  });

  it('are changed by their owner alone', async () => {
    api({ [`GET /reports/dashboards/${ID}/`]: { ...DASHBOARD, is_mine: false } });
    await expect(run(boardEdit.load, event(`${PATH}/edit`))).rejects.toMatchObject({ status: 403 });
  });

  it('are deleted, and one already gone counts as done', async () => {
    for (const answer of [{}, refusal(404)]) {
      api({ [`DELETE /reports/dashboards/${ID}/`]: answer });
      await expect(run(board.actions.delete, event(PATH, {}))).rejects.toMatchObject({
        location: '/reports'
      });
    }
    api({ [`DELETE /reports/dashboards/${ID}/`]: refusal(403, { detail: 'Not yours.' }) });
    expect(await run(board.actions.delete, event(PATH, {}))).toMatchObject({ status: 403 });
  });
});

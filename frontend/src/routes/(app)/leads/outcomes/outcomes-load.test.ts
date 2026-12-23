import { describe, it, expect, vi, beforeEach } from 'vitest';

const getOutcomes = vi.fn();
const importAdSpend = vi.fn();
const clearAdSpend = vi.fn();
vi.mock('#lib/server/v2/leads.js', () => ({
  getOutcomes: (...a: unknown[]) => getOutcomes(...a),
  importAdSpend: (...a: unknown[]) => importAdSpend(...a),
  clearAdSpend: (...a: unknown[]) => clearAdSpend(...a),
  responseDays: (raw: string | null) => ([7, 30, 90].includes(Number(raw)) ? Number(raw) : 30),
  RESPONSE_DAYS: [7, 30, 90]
}));
vi.mock('#lib/server/v2/organization.js', () => ({ viewerIsAdmin: () => true }));

const { load, actions } = await import('./+page.server.js');

describe('outcomes page load', () => {
  beforeEach(() => {
    getOutcomes.mockReset();
  });

  it('returns the period, the measuring dates, the rows and the totals', async () => {
    const rows = [
      {
        profile: 'p1',
        name: 'A',
        won: 1,
        lost: 0,
        win_rate: 100,
        median_seconds_to_win: 60,
        new_leads: 2
      }
    ];
    const totals = { won: 1, lost: 0, win_rate: 100, median_seconds_to_win: 60, new_leads: 2 };
    getOutcomes.mockResolvedValueOnce({
      since: '2026-10-01',
      measured_since: '2026-10-10',
      rows,
      totals
    });
    const cookies = {} as never;
    const out = await (load as any)({ cookies, url: new URL('http://t/leads/outcomes?days=7') });
    expect(getOutcomes).toHaveBeenCalledWith({ cookies }, 7);
    expect(out).toEqual({
      days: 7,
      periods: [7, 30, 90],
      since: '2026-10-01',
      measured_since: '2026-10-10',
      rows,
      totals,
      isAdmin: true
    });
  });
});

describe('ad spend actions', () => {
  const cookies = {} as never;
  const send = (file?: File) => {
    const body = new FormData();
    if (file) body.set('file', file);
    return { cookies, request: new Request('http://t/', { method: 'POST', body }) } as never;
  };
  beforeEach(() => {
    importAdSpend.mockReset();
    clearAdSpend.mockReset();
  });

  it('loads a report', async () => {
    importAdSpend.mockResolvedValueOnce(4);
    expect(await actions.spend(send(new File(['x'], 'a.csv')))).toEqual({ spendLoaded: 4 });
  });

  it('asks for a file before calling the API', async () => {
    expect(await actions.spend(send())).toMatchObject({ status: 400 });
    expect(importAdSpend).not.toHaveBeenCalled();
  });

  it('says why a report was refused', async () => {
    const message = 'Row 2: write the day as 2026-12-31.';
    importAdSpend.mockRejectedValueOnce({ status: 400, body: { error: true, message } });
    const out = await actions.spend(send(new File(['x'], 'a.csv')));
    expect(out).toMatchObject({ status: 400, data: { spendError: message } });
  });

  it('removes it all, or says why not', async () => {
    expect(await actions.clearSpend(send())).toEqual({ spendCleared: true });
    clearAdSpend.mockRejectedValueOnce({ status: 403, body: { error: true, message: 'No.' } });
    expect(await actions.clearSpend(send())).toMatchObject({
      status: 403,
      data: { spendError: 'No.' }
    });
  });
});

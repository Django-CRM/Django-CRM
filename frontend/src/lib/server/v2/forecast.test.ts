import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { getForecast } = await import('./forecast.js');

const cookies = {} as any;
const at = (query = '') => new URL(`http://x/pipeline/forecast${query}`);
const figures = (rows: object[] = []) => ({ won_deals: 1, open_deals: 2, by_currency: rows });
const body = {
  this_month: '2026-12-01',
  months: [
    {
      month: '2026-12-01',
      figures: figures([
        { currency: 'EUR', won: '10.00', expected: '15.50', best_case: '21.00' },
        { currency: 'USD', won: '0.00', expected: '5.00', best_case: '10.00' }
      ])
    }
  ],
  overdue: figures(),
  no_date: figures(),
  people_month: '2026-12-01',
  people: [{ user: null, figures: figures() }]
};

beforeEach(() => apiRequest.mockReset());

describe('getForecast', () => {
  it('splits each figure by currency, as numbers', async () => {
    apiRequest.mockResolvedValueOnce(body);
    const { months, people } = await getForecast({ cookies, url: at() });
    expect(apiRequest.mock.calls[0][0]).toBe('/opportunities/forecast/');
    expect(months[0].figures).toEqual({
      won_deals: 1,
      open_deals: 2,
      won: [
        { currency: 'EUR', amount: 10 },
        { currency: 'USD', amount: 0 }
      ],
      expected: [
        { currency: 'EUR', amount: 15.5 },
        { currency: 'USD', amount: 5 }
      ],
      best_case: [
        { currency: 'EUR', amount: 21 },
        { currency: 'USD', amount: 10 }
      ]
    });
    expect(people[0].user).toBeNull();
  });

  it('asks for the picked month, escaped', async () => {
    apiRequest.mockResolvedValueOnce(body);
    await getForecast({ cookies, url: at('?month=2026-12-01%26x') });
    expect(apiRequest.mock.calls[0][0]).toBe('/opportunities/forecast/?month=2026-12-01%26x');
  });

  it('falls back to this month when the picked one is refused', async () => {
    apiRequest
      .mockRejectedValueOnce(Object.assign(new Error('no'), { status: 400 }))
      .mockResolvedValueOnce(body);
    await getForecast({ cookies, url: at('?month=2020-01-01') });
    expect(apiRequest.mock.calls[1][0]).toBe('/opportunities/forecast/');
  });

  it('lets any other failure through', async () => {
    apiRequest.mockRejectedValueOnce(Object.assign(new Error('down'), { status: 500 }));
    await expect(getForecast({ cookies, url: at('?month=2026-12-01') })).rejects.toThrow('down');
  });
});

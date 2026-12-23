/** The sales forecast: `GET /api/opportunities/forecast/`. */
import type { Cookies } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];

const FIGURES = ['won', 'expected', 'best_case'] as const;

function toFigures(figures: Schemas['ForecastFigures']) {
  const each = (field: (typeof FIGURES)[number]) =>
    figures.by_currency.map((m) => ({ currency: m.currency, amount: Number(m[field]) }));
  return {
    won_deals: figures.won_deals,
    open_deals: figures.open_deals,
    won: each('won'),
    expected: each('expected'),
    best_case: each('best_case')
  };
}

export type ForecastFigures = ReturnType<typeof toFigures>;

/**
 * `?month=` picks whose month the people are split over. A saved link can name
 * a month the forecast has moved past, which the API refuses with a 400, so
 * that one is asked again for this month.
 */
export async function getForecast({ cookies, url }: { cookies: Cookies; url: URL }) {
  const month = url.searchParams.get('month');
  let body: Schemas['Forecast'];
  try {
    const query = month ? `?month=${encodeURIComponent(month)}` : '';
    body = await apiRequest(`/opportunities/forecast/${query}`, {}, { cookies });
  } catch (err) {
    if (!month || apiStatus(err) !== 400) throw err;
    body = await apiRequest('/opportunities/forecast/', {}, { cookies });
  }
  return {
    this_month: body.this_month,
    months: body.months.map((m) => ({ month: m.month, figures: toFigures(m.figures) })),
    overdue: toFigures(body.overdue),
    no_date: toFigures(body.no_date),
    people_month: body.people_month,
    people: body.people.map((p) => ({ user: p.user, figures: toFigures(p.figures) }))
  };
}

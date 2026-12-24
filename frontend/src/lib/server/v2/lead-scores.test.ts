import { beforeEach, describe, expect, it, vi } from 'vitest';

const { apiRequest } = vi.hoisted(() => ({ apiRequest: vi.fn() }));
vi.mock('#lib/api-helpers.js', () => ({ apiRequest }));

import { listLeads } from './leads.js';
import { leadListQuery } from './list-queries.js';
import { pointsText } from '#lib/v2/scoring-rules.js';

const lead = (id: string, score: number | null, created_at: string) => ({ id, score, created_at });
// Highest score first, which is not oldest first.
const rows = (score: number | null) => [
  lead('new', score, '2026-12-02T00:00:00Z'),
  lead('old', score === null ? null : 0, '2026-12-01T00:00:00Z')
];
const reply = (scoring: boolean | undefined, score: number | null) => ({
  open_leads: { open_leads: rows(score) },
  scoring
});
const read = async (query: string) =>
  (await listLeads({ cookies: {} as any }, new URLSearchParams(query))).results.map((r) => r.id);

beforeEach(() => apiRequest.mockReset());

describe('leads by score', () => {
  it('keeps the order the API sent', async () => {
    apiRequest.mockResolvedValue(reply(true, 20));
    expect(await read('sort=score')).toEqual(['new', 'old']);
    expect(await read('')).toEqual(['old', 'new']);
  });

  it('falls back to the usual order when nothing is scored', async () => {
    apiRequest.mockResolvedValue(reply(undefined, null));
    expect(await read('sort=score')).toEqual(['old', 'new']);
  });

  it('forwards only the one order the API knows', () => {
    const query = (q: string) => leadListQuery(new URL(`http://x/leads?${q}`)).get('sort');
    expect(query('sort=score')).toBe('score');
    expect(query('sort=name')).toBeNull();
  });

  it('writes points with their sign', () => {
    expect([pointsText(5), pointsText(-5)]).toEqual(['+5', '\u22125']);
  });
});

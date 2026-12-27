import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { getHomeFigures } = await import('#lib/server/v2/home-figures.js');
const event = { cookies: { get: () => 'token' } } as any;

const stage = (kind: string, order: number, value: number) => ({
  kind,
  order,
  value,
  count: 2,
  label: `Stage ${order}`
});

const activity = (over: Record<string, unknown> = {}) => ({
  id: 'a1',
  user: { name: 'priya' },
  action: 'UPDATE',
  action_display: 'Updated',
  entity_type: 'Lead',
  entity_id: '42',
  entity_name: 'Anya Diaz',
  humanized_time: 'an hour ago',
  ...over
});

const answer = (over: Record<string, unknown> = {}) => ({
  pipeline_by_stage: {},
  revenue_metrics: { pipeline_value: 10 },
  hot_leads: [],
  activities: [],
  ...over
});

describe('getHomeFigures', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  it('keeps open stages only, in board order, measured against the largest', async () => {
    apiRequest.mockResolvedValue(
      answer({
        pipeline_by_stage: {
          WON: stage('won', 3, 900),
          B: stage('open', 2, 50),
          A: stage('open', 1, 200),
          LOST: stage('lost', 4, 10)
        }
      })
    );
    const figures = await getHomeFigures(event);
    expect(figures?.stages.map((s) => [s.code, s.share])).toEqual([
      ['A', 100],
      ['B', 25]
    ]);
  });

  it('says when in one unit', async () => {
    apiRequest.mockResolvedValue(
      answer({
        activities: [
          activity({ humanized_time: '22 hours, 7 minutes ago' }),
          activity({ humanized_time: 'just now' })
        ]
      })
    );
    const figures = await getHomeFigures(event);
    expect(figures?.activity.map((a) => a.when)).toEqual(['22 hours ago', 'just now']);
  });

  it('draws no bar, and divides by nothing, when every stage is empty', async () => {
    apiRequest.mockResolvedValue(answer({ pipeline_by_stage: { A: stage('open', 1, 0) } }));
    expect((await getHomeFigures(event))?.stages[0].share).toBe(0);
  });

  it('links activity to the page that shows the record, in this app’s words', async () => {
    apiRequest.mockResolvedValue(
      answer({ activities: [activity(), activity({ entity_type: 'Case', entity_id: '7' })] })
    );
    const rows = (await getHomeFigures(event))?.activity;
    expect(rows?.[0]).toMatchObject({ what: 'updated lead', href: '/leads/42' });
    expect(rows?.[1]).toMatchObject({ what: 'updated ticket', href: '/tickets/7' });
  });

  it('does not link a deleted record, or a type with no page', async () => {
    apiRequest.mockResolvedValue(
      answer({
        activities: [
          activity({ action: 'DELETE', action_display: 'Deleted' }),
          activity({ entity_type: 'Tags' })
        ]
      })
    );
    const rows = (await getHomeFigures(event))?.activity;
    expect(rows?.map((r) => r.href)).toEqual([null, null]);
  });

  it('names a lead that has no name, and an activity with no user', async () => {
    apiRequest.mockResolvedValue(
      answer({
        hot_leads: [{ id: '1', first_name: null, last_name: null, company: null }],
        activities: [activity({ user: null })]
      })
    );
    const figures = await getHomeFigures(event);
    expect(figures?.hotLeads[0]).toMatchObject({ name: 'Unnamed lead', company: '' });
    expect(figures?.activity[0].who).toBe('System');
  });

  it('answers null rather than failing the page', async () => {
    apiRequest.mockRejectedValue(new Error('HTTP 500'));
    expect(await getHomeFigures(event)).toBeNull();
  });
});

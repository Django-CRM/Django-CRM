import { describe, it, expect, vi, beforeEach } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { listEstimateApprovals, deleteEstimateRule } = await import('./estimate-approvals.js');
const { actions: rules } =
  await import('../../../routes/(app)/settings/estimate-approvals/+page.server.js');
const { actions: queue } = await import('../../../routes/(app)/invoices/approvals/+page.server.js');
const { actions: estimates } =
  await import('../../../routes/(app)/invoices/estimates/+page.server.js');

const cookies = { get: () => 'token' };

function post(fields: Record<string, string | string[]>) {
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) {
    for (const v of [value].flat()) body.append(name, v);
  }
  return { cookies, request: new Request('http://test/', { method: 'POST', body }) } as any;
}

const sent = () => apiRequest.mock.calls[0];

beforeEach(() => {
  apiRequest.mockReset();
});

describe('saving a rule', () => {
  const form = {
    name: 'Big discounts',
    min_discount_percent: '20',
    min_total: '',
    currency: 'USD',
    approver_role: 'ADMIN',
    people_loaded: '1'
  };

  it('sends a blank condition as none, and its currency with it', async () => {
    await rules.save(post({ ...form, approver_ids: ['p1', 'p2'] }));
    expect(sent()[0]).toBe('/invoices/approval-rules/');
    expect(sent()[1]).toEqual({
      method: 'POST',
      body: {
        name: 'Big discounts',
        min_discount_percent: '20',
        min_total: null,
        currency: '',
        approver_role: 'ADMIN',
        approver_ids: ['p1', 'p2']
      }
    });
  });

  it('keeps the currency of a total', async () => {
    await rules.save(post({ ...form, min_total: '5000' }));
    expect(sent()[1].body).toMatchObject({ min_total: '5000', currency: 'USD' });
  });

  it('clears the approvers when nobody is picked', async () => {
    await rules.save(post({ ...form, id: 'r1' }));
    expect(sent()[0]).toBe('/invoices/approval-rules/r1/');
    expect(sent()[1].method).toBe('PUT');
    expect(sent()[1].body.approver_ids).toEqual([]);
  });

  it('leaves the stored approvers alone when the people list did not load', async () => {
    const { people_loaded: _, ...without } = form;
    await rules.save(post({ ...without, id: 'r1' }));
    expect(sent()[1].body).not.toHaveProperty('approver_ids');
  });

  it('turns a rule on and off without touching anything else', async () => {
    await rules.active(post({ id: 'r1', is_active: 'false' }));
    expect(sent()[1]).toEqual({ method: 'PUT', body: { is_active: false } });
  });

  it('says whether a delete only turned the rule off', async () => {
    apiRequest.mockResolvedValueOnce({ id: 'r1', is_active: false }).mockResolvedValueOnce(null);
    expect(await deleteEstimateRule({ cookies } as any, 'r1')).toEqual({ turned_off: true });
    expect(await deleteEstimateRule({ cookies } as any, 'r1')).toEqual({ turned_off: false });
  });
});

describe('the queue', () => {
  it('puts what is yours to decide first and counts it', async () => {
    const row = (id: string, state: string, can_act = false) => ({ id, state, can_act });
    apiRequest.mockResolvedValue({
      approvals: [row('a', 'pending'), row('b', 'approved'), row('c', 'pending', true)]
    });
    const got = await listEstimateApprovals({ cookies } as any);
    expect(got.pending.map((r) => r.id)).toEqual(['c', 'a']);
    expect(got.decided.map((r) => r.id)).toEqual(['b']);
    expect(got.awaiting_you).toBe(1);
  });

  it.each([
    ['approve', { note: 'Fine' }, { note: 'Fine' }],
    ['reject', { reason: 'Too low' }, { reason: 'Too low' }],
    ['cancel', {}, undefined]
  ] as const)('%s posts to its own address', async (verb, fields, body) => {
    await queue[verb](post({ id: 'a1', ...fields }));
    expect(sent()[0]).toBe(`/invoices/approvals/a1/${verb}/`);
    expect(sent()[1].body).toEqual(body);
  });

  it("shows the API's sentence when a decision is refused", async () => {
    apiRequest.mockRejectedValue(
      Object.assign(new Error('x'), { status: 409, body: { message: 'The estimate changed.' } })
    );
    const result = (await queue.approve(post({ id: 'a1' }))) as any;
    expect(result.data.error).toBe('The estimate changed.');
  });
});

it('asks for approval from the estimates list', async () => {
  const result = await estimates.ask(post({ id: 'e1', note: ' Please ' }));
  expect(sent()[0]).toBe('/invoices/estimates/e1/request-approval/');
  expect(sent()[1].body).toEqual({ note: 'Please' });
  expect(result).toEqual({ asked: true });
});

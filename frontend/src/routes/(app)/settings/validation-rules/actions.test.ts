import { beforeEach, describe, expect, it, vi } from 'vitest';

const { apiRequest } = vi.hoisted(() => ({ apiRequest: vi.fn() }));
vi.mock('#lib/api-helpers.js', () => ({ apiRequest }));

import { load as loadList } from './+page.server.js';
import { actions as newActions } from './new/+page.server.js';
import { actions, load } from './[id]/+page.server.js';
import { readableError } from '#lib/server/v2/form-errors.js';

const ID = '11111111-1111-4111-8111-111111111111';
const RULE = {
  name: 'Phone',
  object_key: 'lead',
  match: 'all',
  conditions: [{ field: 'phone', op: 'empty', value: null, extra: 1 }],
  message: 'Add a phone.',
  field: 'phone',
  is_active: true
};
const refusal = (status: number, body: object = {}) =>
  Object.assign(new Error('refused'), { status, body });

function event(rule: unknown, id = ID): any {
  const form = new FormData();
  form.set('rule', typeof rule === 'string' ? rule : JSON.stringify(rule));
  return { cookies: {}, params: { id }, request: { formData: async () => form } };
}

beforeEach(() => {
  apiRequest.mockReset();
});

describe('validation rule pages', () => {
  it('creates a rule from known keys and returns to the list', async () => {
    apiRequest.mockResolvedValueOnce({ id: ID });
    await expect(newActions.save(event({ ...RULE, org: 'x' }))).rejects.toMatchObject({
      status: 303,
      location: '/settings/validation-rules'
    });
    const [path, options] = apiRequest.mock.calls[0];
    expect(path).toBe('/automation/validation-rules/');
    expect(options.body).toEqual({
      ...RULE,
      conditions: [{ field: 'phone', op: 'empty', value: null }]
    });
  });

  it('saves an edit without the record type, which cannot change', async () => {
    apiRequest.mockResolvedValueOnce({ id: ID });
    expect(await actions.save(event(RULE))).toEqual({ saved: true });
    expect(apiRequest.mock.calls[0][1].body).not.toHaveProperty('object_key');
  });

  it('puts each refused part beside its input', async () => {
    apiRequest.mockRejectedValueOnce(
      refusal(400, { errors: { 'conditions[0].op': ['No.'], message: ['Blank.'] } })
    );
    expect(await actions.save(event(RULE))).toMatchObject({
      status: 400,
      data: { save: { general: null, rows: { 'conditions.0': 'No.', message: 'Blank.' } } }
    });
  });

  it('sends nothing for a rule it cannot read or a malformed id', async () => {
    expect(await actions.save(event('{'))).toMatchObject({ status: 400 });
    expect(await actions.save(event('null'))).toMatchObject({ status: 400 });
    expect(await actions.save(event(RULE, 'nope'))).toMatchObject({ status: 400 });
    expect(await actions.remove(event(RULE, 'nope'))).toMatchObject({ status: 400 });
    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('tells a member the page is for admins', async () => {
    apiRequest.mockRejectedValue(refusal(403));
    expect(await loadList({ cookies: {} } as any)).toEqual({ rules: null });
    expect(await load(event(RULE))).toEqual({ rule: null, catalogue: null });
  });

  it('deletes a rule', async () => {
    apiRequest.mockResolvedValueOnce(null);
    await expect(actions.remove(event(RULE))).rejects.toMatchObject({ status: 303 });
    expect(apiRequest.mock.calls[0][1].method).toBe('DELETE');
  });
});

it('shows a broken rule in the words its admin wrote', () => {
  const body = {
    error: true,
    code: 'validation_rule',
    message: 'Add a phone.',
    errors: { phone: ['Add a phone.'] }
  };
  expect(readableError(refusal(400, body), 'Could not save.')).toBe('Add a phone.');
  const other = { ...body, code: undefined };
  expect(readableError(refusal(400, other), 'Could not save.')).toBe('refused');
});

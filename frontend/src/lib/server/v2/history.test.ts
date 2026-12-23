import { beforeEach, describe, expect, it, vi } from 'vitest';

const { apiRequest } = vi.hoisted(() => ({ apiRequest: vi.fn() }));
vi.mock('#lib/api-helpers.js', () => ({ apiRequest }));

import { recordHistory } from './history.js';

const ID = '3f2b8c1e-5a4d-4e8b-9c3a-1d2e3f4a5b6c';
const event = { cookies: {} } as unknown as Parameters<typeof recordHistory>[0];

describe('recordHistory', () => {
  beforeEach(() => {
    apiRequest.mockReset();
  });

  it('asks for one record, a field and a page of it', async () => {
    const page = { results: [], next: null, fields: [] };
    apiRequest.mockResolvedValue(page);
    expect(await recordHistory(event, 'lead', ID)).toEqual(page);
    await recordHistory(event, 'lead', ID, { field: 'custom.a b', offset: 20 });
    expect(apiRequest.mock.calls.map((c) => c[0])).toEqual([
      `/activities/history/lead/${ID}/?`,
      `/activities/history/lead/${ID}/?field=custom.a+b&offset=20`
    ]);
  });

  it('answers null when it cannot be read', async () => {
    apiRequest.mockRejectedValueOnce(new Error('404'));
    expect(await recordHistory(event, 'lead', ID)).toBeNull();
  });

  it('refuses an id that is not one before calling the API', async () => {
    await expect(recordHistory(event, 'lead', '../x')).rejects.toMatchObject({ status: 404 });
    expect(apiRequest).not.toHaveBeenCalled();
  });
});

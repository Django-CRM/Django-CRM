import { describe, it, expect, vi, beforeEach } from 'vitest';
const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: unknown[]) => apiRequest(...a)
}));
const { listBin, restoreFromBin, deleteFromBin, BIN_PAGE } = await import('./recycle-bin.js');

const cookies = { get: () => 'token' } as unknown as import('@sveltejs/kit').Cookies;
beforeEach(() => {
  apiRequest.mockReset();
});

describe('listBin', () => {
  it('ask for right limit and offset', async () => {
    const response = { results: [] };

    apiRequest.mockResolvedValue(response);

    const result = await listBin({ cookies }, 50);

    expect(result).toEqual(response);

    expect(apiRequest).toHaveBeenCalledWith(
      `/recycle-bin/?limit=${BIN_PAGE}&offset=50`,
      { expectedStatuses: [404] },
      { cookies }
    );
  });
});

it('returns null when API responds with 404', async () => {
  apiRequest.mockRejectedValue({ status: 404 });

  const result = await listBin({ cookies }, 0);

  expect(result).toBeNull();
});

it('throws when API returns another error', async () => {
  const error = { status: 500 };

  apiRequest.mockRejectedValue(error);

  await expect(listBin({ cookies }, 0)).rejects.toBe(error);
});

describe('restoreFromBin and deleteFromBin', () => {
  const id = '123e4567-e89b-12d3-a456-426614174000';
  it('rejects an invalid ID before making an API request', async () => {
    await expect(restoreFromBin({ cookies }, 'invalid-id')).rejects.toMatchObject({ status: 404 });

    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('rejects an invalid ID before making a delete API request', async () => {
    await expect(deleteFromBin({ cookies }, 'invalid-id')).rejects.toMatchObject({ status: 404 });

    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('restores an item using the correct path and method', async () => {
    apiRequest.mockResolvedValue({});

    await restoreFromBin({ cookies }, id);

    expect(apiRequest).toHaveBeenCalledWith(
      `/recycle-bin/${id}/restore/`,
      { method: 'POST', expectedStatuses: [404, 409] },
      { cookies }
    );
  });

  it('deletes an item using the correct path and method', async () => {
    apiRequest.mockResolvedValue(undefined);

    await deleteFromBin({ cookies }, id);

    expect(apiRequest).toHaveBeenCalledWith(
      `/recycle-bin/${id}/`,
      { method: 'DELETE', expectedStatuses: [403, 404] },
      { cookies }
    );
  });
});

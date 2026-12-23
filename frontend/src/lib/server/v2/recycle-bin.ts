/** The recycle bin API, behind `/settings/recycle-bin`. Server-only. */
import type { Cookies } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import { checkId } from '#lib/server/v2/custom-objects.js';
import type { components } from '#lib/api-schema.js';

type Event = { cookies: Cookies };
type Schemas = components['schemas'];

export const BIN_PAGE = 25;

/** One page of the bin, or null where the API has none yet. */
export async function listBin(
  { cookies }: Event,
  offset: number
): Promise<Schemas['RecycleBinListResponse'] | null> {
  try {
    return await apiRequest(
      `/recycle-bin/?limit=${BIN_PAGE}&offset=${offset}`,
      { expectedStatuses: [404] },
      { cookies }
    );
  } catch (err) {
    if (apiStatus(err) === 404) return null;
    throw err;
  }
}

export async function restoreFromBin(
  { cookies }: Event,
  id: string
): Promise<Schemas['RecycleBinRestoreResponse']> {
  checkId(id);
  return await apiRequest(
    `/recycle-bin/${id}/restore/`,
    { method: 'POST', expectedStatuses: [404, 409] },
    { cookies }
  );
}

export async function deleteFromBin({ cookies }: Event, id: string) {
  checkId(id);
  await apiRequest(
    `/recycle-bin/${id}/`,
    { method: 'DELETE', expectedStatuses: [403, 404] },
    { cookies }
  );
}

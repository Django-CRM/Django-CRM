/**
 * A record's change history: who changed which field, when, and from what to
 * what. Asked for by `RecordHistory` when someone opens it.
 */
import type { Cookies } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import type { components } from '#lib/api-schema.js';
import { checkId } from '#lib/server/v2/custom-objects.js';

export type RecordHistory = components['schemas']['RecordHistoryResponse'];

/** Null when it cannot be read, an older API without a history included. */
export async function recordHistory(
  { cookies }: { cookies: Cookies },
  object: string,
  id: string,
  { field = '', offset = 0 }: { field?: string; offset?: number } = {}
): Promise<RecordHistory | null> {
  checkId(id);
  const query = new URLSearchParams();
  if (field) query.set('field', field);
  if (offset > 0) query.set('offset', String(offset));
  try {
    return await apiRequest(
      `/activities/history/${encodeURIComponent(object)}/${id}/?${query}`,
      { quietErrors: true },
      { cookies }
    );
  } catch {
    return null;
  }
}

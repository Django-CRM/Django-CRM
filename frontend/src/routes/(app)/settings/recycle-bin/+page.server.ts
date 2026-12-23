import { fail } from '@sveltejs/kit';
import { apiStatus } from '#lib/api-errors.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { BIN_PAGE, deleteFromBin, listBin, restoreFromBin } from '#lib/server/v2/recycle-bin.js';
import { recordHref, UUID } from '#lib/v2/custom-objects.js';
import type { Actions, PageServerLoad } from './$types';

const GONE = 'This is no longer in the recycle bin.';

export const load: PageServerLoad = async (event) => {
  const offset = Math.max(0, Number.parseInt(event.url.searchParams.get('offset') ?? '0', 10) || 0);
  return { bin: await listBin(event, offset), offset, pageSize: BIN_PAGE };
};

/** Why it was refused, for the page to show. */
function refused(err: unknown, fallback: string) {
  return fail(400, { error: apiStatus(err) === 404 ? GONE : readableError(err, fallback) });
}

export const actions: Actions = {
  async restore(event) {
    const id = String((await event.request.formData()).get('id') ?? '');
    if (!UUID.test(id)) return fail(400, { error: GONE });
    try {
      const done = await restoreFromBin(event, id);
      return {
        restored: {
          path: recordHref(done.object_key, done.record_id),
          linksLost: done.links_lost
        }
      };
    } catch (err) {
      return refused(err, 'Could not restore it.');
    }
  },

  async remove(event) {
    const id = String((await event.request.formData()).get('id') ?? '');
    if (!UUID.test(id)) return fail(400, { error: GONE });
    try {
      await deleteFromBin(event, id);
    } catch (err) {
      return refused(err, 'Could not delete it.');
    }
    return { removed: true };
  }
};

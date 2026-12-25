/**
 * Choose an organization. Somebody who has none goes straight to creating one,
 * and somebody who has just signed in and has only one goes straight into it.
 */

import { redirect, fail } from '@sveltejs/kit';
import { takePage } from '#lib/server/after-login.js';
import { describeError } from '#lib/server/log-safe.js';
import { myOrgs } from '#lib/server/my-orgs.js';
import { openOrg } from '#lib/server/open-org.js';
import type { Actions, PageServerLoad } from './$types';

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const load: PageServerLoad = async (event) => {
  const orgs = await myOrgs(event.cookies);
  if (orgs?.length === 0) redirect(303, '/org/new');
  // Not with an organization already open: that person came here on purpose.
  if (orgs?.length === 1 && !event.locals.org && (await opened(event, orgs[0].id))) {
    redirect(303, takePage(event.cookies));
  }
  return { orgs: orgs ?? [], failed: orgs === null };
};

export const actions: Actions = {
  selectOrg: async (event) => {
    const formData = await event.request.formData();
    const orgId = formData.get('org_id')?.toString();

    if (!orgId || !UUID_RE.test(orgId)) {
      return fail(400, { error: 'Invalid Organization ID' });
    }
    if (!event.cookies.get('jwt_access')) redirect(307, '/login');
    if (!(await opened(event, orgId))) {
      return fail(500, { error: 'Failed to switch organization' });
    }
    redirect(303, takePage(event.cookies));
  }
};

async function opened(event: Parameters<typeof openOrg>[0], orgId: string) {
  try {
    await openOrg(event, orgId);
    return true;
  } catch (error) {
    console.error('Org switch failed:', describeError(error));
    return false;
  }
}

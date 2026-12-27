import { getToday } from '#lib/server/v2/today.js';
import { getCurrentGoals } from '#lib/server/v2/goals.js';
import { getHomeFigures } from '#lib/server/v2/home-figures.js';
import { getModules } from '#lib/server/v2/modules.js';
import { isOn } from '#lib/v2/modules.js';
import type { PageServerLoad } from './$types';

/**
 * Today, plus the goals running today and the figures beside them.
 *
 * Requests in parallel rather than one: `/dashboard/today/` builds the
 * queue, and nothing waits on it. `getCurrentGoals` and `getHomeFigures` swallow
 * their own failures, so an outage in either costs its cards and not the page. The strip is not asked for while Goals is off.
 */
export const load: PageServerLoad = async (event) => {
  const modules = getModules(event).then((answer) => answer?.modules);
  const [today, goals, figures] = await Promise.all([
    getToday(event),
    modules.then((on) => (isOn(on, 'goals') ? getCurrentGoals(event) : [])),
    getHomeFigures(event)
  ]);
  return { ...today, goals, figures };
};

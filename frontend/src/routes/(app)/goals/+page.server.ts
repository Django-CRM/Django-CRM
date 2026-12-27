import { listGoals } from '#lib/server/v2/goals.js';
import { listView } from '#lib/server/v2/list-view.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const view = listView(event, 'goals', ['pace', 'table']);
  return { view, ...(await listGoals(event)) };
};

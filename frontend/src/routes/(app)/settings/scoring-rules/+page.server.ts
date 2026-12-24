import { listScoringRules } from '#lib/server/v2/scoring-rules.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies }) => ({
  rules: (await listScoringRules({ cookies }))?.results ?? null
});

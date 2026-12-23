import { listValidationRules } from '#lib/server/v2/validation-rules.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies }) => ({
  rules: await listValidationRules({ cookies })
});

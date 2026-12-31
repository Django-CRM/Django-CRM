/** The email templates API: the settings page and the Email menus. Server-only. */
import { error, type Cookies } from '@sveltejs/kit';
import { apiRequest, type FormBody } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import { checkId } from '#lib/server/v2/custom-objects.js';
import type { components } from '#lib/api-schema.js';

type Event = { cookies: Cookies };
type Schemas = components['schemas'];

// The hosted web app can run ahead of its API during a release.
export const NOT_AVAILABLE = 'Email templates are not available here.';

export async function listEmailTemplates({
  cookies
}: Event): Promise<Schemas['EmailTemplateListResponse']> {
  try {
    return await apiRequest('/email-templates/', { expectedStatuses: [404] }, { cookies });
  } catch (err) {
    if (apiStatus(err) === 404) error(404, NOT_AVAILABLE);
    throw err;
  }
}

/**
 * Every template filled in for one person, and the reader's email log address.
 * `templates` is null when they cannot be read: the Email button then opens a
 * blank email, as it does with none.
 */
export async function templatesFor(
  { cookies }: Event,
  kind: 'lead' | 'contact',
  id: string
): Promise<{ templates: Schemas['EmailTemplate'][] | null; logAddress: string | null }> {
  try {
    const resp: Schemas['EmailTemplateListResponse'] = await apiRequest(
      `/email-templates/?${kind}=${encodeURIComponent(id)}`,
      { quietErrors: true },
      { cookies }
    );
    return { templates: resp?.results ?? [], logAddress: resp?.log_address ?? null };
  } catch {
    return { templates: null, logAddress: null };
  }
}

export async function saveEmailTemplate(
  { cookies }: Event,
  id: string,
  body: FormBody<Schemas['EmailTemplateRequest']>
): Promise<Schemas['EmailTemplate']> {
  if (!id) return await apiRequest('/email-templates/', { method: 'POST', body }, { cookies });
  checkId(id);
  return await apiRequest(`/email-templates/${id}/`, { method: 'PATCH', body }, { cookies });
}

export async function deleteEmailTemplate({ cookies }: Event, id: string): Promise<void> {
  checkId(id);
  await apiRequest(`/email-templates/${id}/`, { method: 'DELETE' }, { cookies });
}

import { json } from '@sveltejs/kit';
import { createAccount } from '#lib/server/v2/accounts.js';
import { createContact } from '#lib/server/v2/contacts.js';
import { myProfileId } from '#lib/server/v2/leads.js';
import { saveRefusal } from '#lib/server/v2/record-custom-fields.js';
import { apiStatus } from '#lib/api-errors.js';
import type { RequestHandler } from './$types';

/**
 * A record made from inside another form, which keeps what is typed there. The
 * API decides who may create one and what it must carry.
 */
export const POST: RequestHandler = async ({ params, request, cookies }) => {
  if (!cookies.get('jwt_access')) return json({ error: 'Not signed in.' }, { status: 401 });
  const sent: unknown = await request.json().catch(() => null);
  const fields = sent && typeof sent === 'object' ? (sent as Record<string, unknown>) : {};
  const text = (key: string) => {
    const value = fields[key];
    return typeof value === 'string' ? value.trim() : '';
  };

  try {
    const assigned_to = await myProfileId(cookies);
    if (params.kind === 'account') {
      const name = text('name');
      if (!name) return json({ error: 'Give the account a name.' }, { status: 400 });
      const { id } = await createAccount({ cookies }, { name, assigned_to });
      return json({ id, name });
    }
    if (params.kind === 'contact') {
      const [first_name, last_name] = [text('first_name'), text('last_name')];
      if (!first_name || !last_name) {
        return json({ error: 'Give a first and a last name.' }, { status: 400 });
      }
      const values = { first_name, last_name, email: text('email'), account: text('account') };
      const { id } = await createContact({ cookies }, { ...values, assigned_to });
      return json({ id, name: `${first_name} ${last_name}` });
    }
  } catch (err) {
    const { error } = saveRefusal(err, [], `Could not add this ${params.kind}.`);
    // One or two fields here, so the field's name in front says nothing.
    return json(
      { error: error.replace(/^[a-z_]+: /, '') },
      { status: apiStatus(err) === 403 ? 403 : 400 }
    );
  }
  return json({ error: 'Not found.' }, { status: 404 });
};

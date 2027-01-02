import { fail } from '@sveltejs/kit';
import { book, getPage } from '#lib/server/public-booking.js';
import type { Actions, PageServerLoad } from './$types';

/** A visitor's side of a booking link. No sign-in. */
export const load: PageServerLoad = async (event) => ({
  page: await getPage(event, event.params.slug)
});

export const actions: Actions = {
  default: async (event) => {
    const form = await event.request.formData();
    const text = (name: string) => String(form.get(name) ?? '').trim();
    const answer = await book(event, event.params.slug, {
      start: text('start'),
      name: text('name'),
      email: text('email'),
      phone: text('phone'),
      note: text('note'),
      timezone: text('timezone'),
      website: text('website')
    });
    if (!answer.ok) return fail(answer.status, { error: answer.message });
    return { booked: { startsAt: answer.data.starts_at, email: text('email') } };
  }
};

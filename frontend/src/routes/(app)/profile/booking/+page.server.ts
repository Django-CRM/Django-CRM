import { fail } from '@sveltejs/kit';
import {
  cancelBooking,
  loadBookings,
  newBookingLink,
  saveBookingPage
} from '#lib/server/v2/bookings.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { listTimezones } from '#lib/server/v2/organization.js';
import { pagePayload } from '#lib/v2/bookings.js';
import type { Actions, PageServerLoad } from './$types';

/** Your own booking link. No role check: the API answers only for the caller. */
export const load: PageServerLoad = async (event) => {
  const [bookings, timezones] = await Promise.all([
    loadBookings(event),
    listTimezones(event.cookies).catch((): { name: string; label: string }[] => [])
  ]);
  // A stored zone the list lacks still needs its option, or a save would change it.
  const zone = bookings.page.timezone;
  if (!timezones.some((z) => z.name === zone)) timezones.unshift({ name: zone, label: zone });
  return { ...bookings, timezones };
};

export const actions: Actions = {
  save: async (event) => {
    try {
      await saveBookingPage(event, pagePayload(await event.request.formData()));
    } catch (err) {
      // "hours: Choose at least one day." without the API's name for the field.
      const said = readableError(err, 'Could not save your booking link.');
      return fail(400, { error: said.replace(/^[a-z_]+: /, '') });
    }
    return { saved: true };
  },
  newLink: async (event) => {
    try {
      await newBookingLink(event);
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not make a new link.') });
    }
    return { saved: true };
  },
  cancel: async (event) => {
    const id = String((await event.request.formData()).get('id') ?? '');
    try {
      await cancelBooking(event, id);
    } catch (err) {
      return fail(400, { error: readableError(err, 'Could not cancel the meeting.') });
    }
    return { cancelled: true };
  }
};

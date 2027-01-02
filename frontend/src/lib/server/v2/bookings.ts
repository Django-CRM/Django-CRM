/**
 * Your own booking link and the meetings people booked with it
 * (`/api/bookings/`, hosted only). The API answers only for the caller.
 */
import { error, type Cookies } from '@sveltejs/kit';
import { apiRequest } from '#lib/api-helpers.js';
import { apiStatus } from '#lib/api-errors.js';
import { checkId } from '#lib/server/v2/custom-objects.js';
import type { components } from '#lib/enterprise-api-schema.js';

type Event = { cookies: Cookies };
type Schemas = components['schemas'];
export type BookingPage = Schemas['BookingPage'];
export type Booking = Schemas['Booking'];

/** A self-hosted API has no booking links: the page is then not there. */
export async function loadBookings(event: Event): Promise<{
  page: BookingPage;
  upcoming: Booking[];
  past: Booking[];
}> {
  const options = { quietErrors: true, expectedStatuses: [404] };
  const { cookies } = event;
  try {
    const list = async (query: string) => {
      const answer: Schemas['BookingListResponse'] = await apiRequest(
        `/bookings/${query}`,
        options,
        { cookies }
      );
      return answer.bookings ?? [];
    };
    const [page, upcoming, past] = await Promise.all([
      apiRequest('/bookings/page/', options, { cookies }) as Promise<BookingPage>,
      list(''),
      list('?past=true')
    ]);
    return { page, upcoming, past };
  } catch (err) {
    if (apiStatus(err) === 404) throw error(404, 'Not found');
    throw err;
  }
}

export const saveBookingPage = (
  event: Event,
  body: Schemas['BookingPageRequest']
): Promise<BookingPage> =>
  apiRequest('/bookings/page/', { method: 'PUT', body }, { cookies: event.cookies });

export const newBookingLink = (event: Event): Promise<BookingPage> =>
  apiRequest('/bookings/page/new-link/', { method: 'POST' }, { cookies: event.cookies });

export function cancelBooking(event: Event, id: string): Promise<Booking> {
  checkId(id);
  return apiRequest(`/bookings/${id}/cancel/`, { method: 'POST' }, { cookies: event.cookies });
}

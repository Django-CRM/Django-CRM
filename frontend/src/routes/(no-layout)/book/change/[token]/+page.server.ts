import { fail } from '@sveltejs/kit';
import { cancelMeeting, getMeeting, moveMeeting } from '#lib/server/public-booking.js';
import type { Actions, PageServerLoad } from './$types';

/** The link in a booking email. Opening it changes nothing: mail scanners open every link. */
export const load: PageServerLoad = async (event) => {
  // The address is the key to this meeting: no other site may be told it.
  event.setHeaders({ 'referrer-policy': 'no-referrer' });
  return { meeting: await getMeeting(event, event.params.token) };
};

export const actions: Actions = {
  cancel: async (event) => {
    const answer = await cancelMeeting(event, event.params.token);
    if (!answer.ok) return fail(answer.status, { error: answer.message });
    return { done: 'cancelled' as const };
  },
  move: async (event) => {
    const start = String((await event.request.formData()).get('start') ?? '');
    const answer = await moveMeeting(event, event.params.token, start);
    if (!answer.ok) return fail(answer.status, { error: answer.message });
    return { done: 'moved' as const };
  }
};

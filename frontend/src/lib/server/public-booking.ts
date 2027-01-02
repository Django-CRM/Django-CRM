/**
 * The booking pages a visitor uses (`/api/public/booking/`, hosted only).
 *
 * Not built on `apiRequest`, which sends the sign-in cookie: a member opening
 * their own link must see what a stranger sees.
 */
import { error } from '@sveltejs/kit';
import * as env from '$app/env/public';
import { relayHeaders } from '#lib/server/relay.js';
import type { components } from '#lib/enterprise-api-schema.js';

type Schemas = components['schemas'];
type Event = { request: Request; getClientAddress: () => string };
export type Answer<T> = { ok: true; data: T } | { ok: false; status: number; message: string };

const BUSY = 'Too many tries from here. Wait a while and try again.';
const FAILED = 'That did not work. Try again.';

/** The first sentence in a refusal: `{detail}`, or `{field: [message]}`. */
function sentence(body: unknown): string {
  if (typeof body === 'string') return body;
  if (Array.isArray(body)) return sentence(body[0]);
  if (body && typeof body === 'object') {
    const values = body as Record<string, unknown>;
    return sentence(values.detail ?? values.errors ?? Object.values(values)[0]);
  }
  return '';
}

async function call<T>(event: Event, path: string, body?: object): Promise<Answer<T>> {
  const response = await fetch(`${env.PUBLIC_DJANGO_API_URL}/api/public/booking/${path}`, {
    method: body ? 'POST' : 'GET',
    headers: {
      Accept: 'application/json',
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...relayHeaders(event)
    },
    ...(body ? { body: JSON.stringify(body) } : {})
  });
  if (response.status === 404) throw error(404, 'This booking link does not work any more.');
  const answer: unknown = await response.json().catch(() => null);
  if (response.ok) return { ok: true, data: answer as T };
  const message =
    response.status === 429 ? BUSY : response.status < 500 ? sentence(answer) || FAILED : FAILED;
  return { ok: false, status: response.status, message };
}

async function read<T>(event: Event, path: string): Promise<T> {
  const answer = await call<T>(event, path);
  if (!answer.ok) throw error(answer.status === 429 ? 429 : 502, answer.message);
  return answer.data;
}

const page = (slug: string) => `pages/${encodeURIComponent(slug)}/`;
const manage = (token: string) => `manage/${encodeURIComponent(token)}/`;

export const getPage = (event: Event, slug: string) =>
  read<Schemas['PublicPage']>(event, page(slug));

export const book = (event: Event, slug: string, body: Schemas['BookRequest']) =>
  call<Schemas['Booked']>(event, `${page(slug)}book/`, body);

export const getMeeting = (event: Event, token: string) =>
  read<Schemas['PublicBooking']>(event, manage(token));

export const cancelMeeting = (event: Event, token: string) =>
  call<Schemas['PublicBooking']>(event, `${manage(token)}cancel/`, {});

export const moveMeeting = (event: Event, token: string, start: string) =>
  call<Schemas['PublicBooking']>(event, `${manage(token)}move/`, { start });

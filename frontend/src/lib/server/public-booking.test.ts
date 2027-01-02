import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
const { setRelaySecret } = await import('../../../test/stubs/app-env-private.js');
const { book, cancelMeeting, getMeeting, getPage } = await import('./public-booking.js');

const fetchMock = vi.fn();
const event = {
  getClientAddress: () => '198.51.100.7',
  request: new Request('http://app.test/', { headers: { cookie: 'jwt_access=secret' } })
};
const answers = (status: number, body: unknown) =>
  fetchMock.mockResolvedValue(new Response(JSON.stringify(body), { status }));

beforeEach(() => {
  setRelaySecret('r'.repeat(48));
  fetchMock.mockReset();
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const details = { start: 's', name: 'n', email: 'e', timezone: 'UTC' };

describe('public booking calls', () => {
  it('sends the visitor address and never their sign-in', async () => {
    answers(200, { starts: [] });
    await getPage(event, 'asha/../x');
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/public\/booking\/pages\/asha%2F\.\.%2Fx\/$/);
    expect(init.headers['X-BottleCRM-Client-IP']).toBe('198.51.100.7');
    expect(JSON.stringify(init)).not.toContain('secret');
  });

  it('is a 404 for a link that is gone', async () => {
    answers(404, { detail: 'Not found.' });
    await expect(getPage(event, 'x')).rejects.toMatchObject({ status: 404 });
    await expect(getMeeting(event, 'x')).rejects.toMatchObject({ status: 404 });
    await expect(book(event, 'x', details)).rejects.toMatchObject({ status: 404 });
  });

  it.each([
    [400, { detail: 'That time is no longer free.' }, 'That time is no longer free.'],
    [400, { detail: ['Taken.'], code: ['refused'] }, 'Taken.'],
    [400, { email: ['Enter a valid email address.'] }, 'Enter a valid email address.'],
    [429, { detail: 'Request was throttled.' }, 'Too many tries from here.'],
    [500, { detail: 'Traceback' }, 'That did not work.']
  ])('puts a %i into words', async (status, body, message) => {
    answers(status, body);
    const answer = await book(event, 'x', details);
    expect(answer).toMatchObject({ ok: false, message: expect.stringContaining(message) });
  });

  it('cancels with a POST', async () => {
    answers(200, { status: 'cancelled' });
    expect(await cancelMeeting(event, 'a:b')).toMatchObject({ ok: true });
    expect(fetchMock.mock.calls[0][1].method).toBe('POST');
  });
});

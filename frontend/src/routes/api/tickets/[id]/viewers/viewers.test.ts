import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('#lib/api-helpers.js', () => ({ apiRequest: vi.fn() }));
import { apiRequest } from '#lib/api-helpers.js';
import { DELETE, POST } from './+server.js';

const asked = vi.mocked(apiRequest);
type Event = Parameters<typeof POST>[0] & Parameters<typeof DELETE>[0];

const event = (body?: string) =>
  ({
    params: { id: 't/1' },
    cookies: {},
    request: new Request('http://x/', { method: 'POST', body })
  }) as unknown as Event;

describe('who else has the ticket open', () => {
  beforeEach(() => {
    asked.mockReset();
  });

  it('passes on only whether a reply is being written', async () => {
    const viewers = [{ id: '1', name: 'Ravi', replying: true }];
    asked.mockResolvedValue({ viewers });
    const response = await POST(event('{"replying":true,"name":"Someone else"}'));
    expect(await response.json()).toEqual({ viewers });
    expect(asked.mock.calls[0][0]).toBe('/cases/t%2F1/viewers/');
    expect(asked.mock.calls[0][1]?.body).toEqual({ replying: true });
  });

  it.each(['', 'not json', '{"replying":"yes"}', 'null'])('reads %j as not replying', async (b) => {
    asked.mockResolvedValue({ viewers: [] });
    await POST(event(b));
    expect(asked.mock.calls[0][1]?.body).toEqual({ replying: false });
  });

  it('answers nobody when the API cannot say', async () => {
    asked.mockRejectedValue(new Error('down'));
    expect(await (await POST(event('{}'))).json()).toEqual({ viewers: [] });
    expect((await DELETE(event())).status).toBe(204);
  });
});

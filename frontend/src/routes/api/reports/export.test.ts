import { beforeEach, describe, expect, it, vi } from 'vitest';

const forward = vi.fn(async (..._a: unknown[]) => new Response('csv'));
vi.mock('#lib/server/v2/csv-export.js', () => ({
  forwardCsvExport: (...a: unknown[]) => forward(...a)
}));
const { GET } = await import('./[id]/export/+server.js');
const ask = (id: string) => (GET as any)({ params: { id } }) as Promise<Response>;

describe('report CSV proxy', () => {
  beforeEach(() => forward.mockClear());

  it('forwards a report id', async () => {
    const id = '0d6f6f0e-3f1b-4a57-9d0e-0d6f0a5a7c11';
    expect(await (await ask(id)).text()).toBe('csv');
    expect(forward.mock.calls[0][1]).toBe(`/reports/${id}/export/`);
  });

  it('forwards nothing else', async () => {
    expect((await ask('../users')).status).toBe(404);
    expect(forward).not.toHaveBeenCalled();
  });
});

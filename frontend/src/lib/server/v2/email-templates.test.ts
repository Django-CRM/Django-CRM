import { beforeEach, describe, expect, it, vi } from 'vitest';

const { apiRequest } = vi.hoisted(() => ({ apiRequest: vi.fn() }));
vi.mock('#lib/api-helpers.js', () => ({ apiRequest }));

import { deleteEmailTemplate, saveEmailTemplate, templatesFor } from './email-templates.js';

const event = { cookies: {} } as any;
const ID = '3f0c9c5e-3f7e-4b0a-9a55-0f3b6f1f2a10';
const BODY = { name: 'N', subject: '', body: 'B', shared: false };

beforeEach(() => {
  apiRequest.mockReset();
});

describe('templatesFor', () => {
  it('asks for them filled in for the person', async () => {
    apiRequest.mockResolvedValue({ results: [{ id: '1' }], log_address: 'me@in.x' });
    expect(await templatesFor(event, 'lead', ID)).toEqual({
      templates: [{ id: '1' }],
      logAddress: 'me@in.x'
    });
    expect(apiRequest.mock.calls[0][0]).toBe(`/email-templates/?lead=${ID}`);
  });

  it('has no log address on an API without one', async () => {
    apiRequest.mockResolvedValue({ results: [] });
    expect((await templatesFor(event, 'lead', ID)).logAddress).toBeNull();
  });

  it('is null when they cannot be read, so the page still loads', async () => {
    apiRequest.mockRejectedValue(new Error('404'));
    expect((await templatesFor(event, 'contact', ID)).templates).toBeNull();
  });
});

describe('saving and deleting', () => {
  it('creates without an id and changes with one', async () => {
    await saveEmailTemplate(event, '', BODY);
    await saveEmailTemplate(event, ID, BODY);
    expect(apiRequest.mock.calls.map(([url, o]) => [url, o.method])).toEqual([
      ['/email-templates/', 'POST'],
      [`/email-templates/${ID}/`, 'PATCH']
    ]);
  });

  it('never puts something that is not an id in the address', async () => {
    await expect(deleteEmailTemplate(event, '../macros/1')).rejects.toBeTruthy();
    expect(apiRequest).not.toHaveBeenCalled();
  });
});

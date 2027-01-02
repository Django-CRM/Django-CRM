import { describe, expect, it, vi } from 'vitest';
import * as route from './+server.js';

const ORG = '11111111-2222-4333-8444-555555555555';

describe('the portal sign-out', () => {
  it("drops the session and returns to that organization's sign-in", () => {
    const cookies = { get: () => ORG, delete: vi.fn() };
    let thrown: unknown;
    try {
      route.POST({ cookies } as any);
    } catch (error) {
      thrown = error;
    }
    expect(thrown).toMatchObject({ status: 303, location: `/portal/login/${ORG}` });
    expect(cookies.delete).toHaveBeenCalledWith('portal_access', { path: '/' });
  });

  it('cannot be set off by a link', () => {
    expect('GET' in route).toBe(false);
  });
});

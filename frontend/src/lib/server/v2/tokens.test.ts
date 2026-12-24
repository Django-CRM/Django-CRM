import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { listMyTokens, listOrgTokens } = await import('./tokens.js');

const cookies = { get: () => 'token' } as any;

function myToken(over: Record<string, unknown> = {}) {
  return {
    id: 't1',
    name: 'Token',
    prefix: 'crm_abc',
    scopes: [],
    created_at: '2026-01-01T00:00:00Z',
    last_used_at: null,
    expires_at: null,
    revoked_at: null,
    ...over
  };
}

function orgToken(over: Record<string, unknown> = {}) {
  return {
    ...myToken(),
    is_live: true,
    owner: { id: 'p1', name: 'Ada Lovelace', email: 'ada@example.com', is_active: true },
    ...over
  };
}

describe('listMyTokens', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-06-01T12:00:00Z'));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('marks only unrevoked and unexpired tokens as live and counts only those', async () => {
    apiRequest.mockResolvedValue({
      tokens: [
        myToken({ id: 'no-expiry', expires_at: null, revoked_at: null }),
        myToken({ id: 'expiring-later', expires_at: '2026-06-02T00:00:00Z', revoked_at: null }),
        myToken({ id: 'expired-past', expires_at: '2026-05-31T23:59:59Z', revoked_at: null }),
        myToken({ id: 'expired-now', expires_at: '2026-06-01T12:00:00Z', revoked_at: null }),
        myToken({ id: 'revoked', expires_at: null, revoked_at: '2026-05-15T00:00:00Z' }),
        myToken({
          id: 'revoked-future-expiry',
          expires_at: '2026-12-31T00:00:00Z',
          revoked_at: '2026-05-15T00:00:00Z'
        })
      ]
    });

    const { tokens, live } = await listMyTokens({ cookies });
    const byId = Object.fromEntries(tokens.map((t) => [t.id, t.is_live]));

    expect(byId).toEqual({
      'no-expiry': true,
      'expiring-later': true,
      'expired-past': false,
      'expired-now': false,
      revoked: false,
      'revoked-future-expiry': false
    });
    expect(live).toBe(2);
  });

  it('orders live first, then most recently used, with never-used last in its group', async () => {
    apiRequest.mockResolvedValue({
      tokens: [
        myToken({
          id: 'dead-never',
          revoked_at: '2026-05-01T00:00:00Z',
          last_used_at: null
        }),
        myToken({
          id: 'live-older',
          last_used_at: '2026-05-10T00:00:00Z'
        }),
        myToken({
          id: 'dead-newer',
          expires_at: '2026-05-20T00:00:00Z',
          last_used_at: '2026-05-19T00:00:00Z'
        }),
        myToken({
          id: 'live-never',
          last_used_at: null
        }),
        myToken({
          id: 'live-newer',
          last_used_at: '2026-05-25T00:00:00Z'
        }),
        myToken({
          id: 'dead-older',
          revoked_at: '2026-05-01T00:00:00Z',
          last_used_at: '2026-04-01T00:00:00Z'
        })
      ]
    });

    const { tokens } = await listMyTokens({ cookies });

    expect(tokens.map((t) => t.id)).toEqual([
      'live-newer',
      'live-older',
      'live-never',
      'dead-newer',
      'dead-older',
      'dead-never'
    ]);
  });
});

describe('listOrgTokens', () => {
  beforeEach(() => {
    apiRequest.mockReset();
  });

  it('orders live first, then most recently used, with never-used last in its group', async () => {
    apiRequest.mockResolvedValue({
      tokens: [
        orgToken({ id: 'dormant-never', is_live: false, last_used_at: null }),
        orgToken({ id: 'live-never', is_live: true, last_used_at: null }),
        orgToken({ id: 'dormant-used', is_live: false, last_used_at: '2026-05-20T00:00:00Z' }),
        orgToken({ id: 'live-older', is_live: true, last_used_at: '2026-05-01T00:00:00Z' }),
        orgToken({ id: 'live-newer', is_live: true, last_used_at: '2026-05-25T00:00:00Z' })
      ],
      totals: { count: 5, live: 3, orphaned: 0, unused_90d: 0 }
    });

    const res = await listOrgTokens({ cookies });

    expect(res.forbidden).toBe(false);
    if (!res.forbidden) {
      expect(res.tokens.map((t) => t.id)).toEqual([
        'live-newer',
        'live-older',
        'live-never',
        'dormant-used',
        'dormant-never'
      ]);
    }
  });

  it('includes in orphaned_ids only live tokens whose owner is inactive', async () => {
    apiRequest.mockResolvedValue({
      tokens: [
        orgToken({
          id: 'live-inactive-owner',
          is_live: true,
          last_used_at: '2026-05-25T00:00:00Z',
          owner: { id: 'p1', name: 'Ex Member', email: 'ex@example.com', is_active: false }
        }),
        orgToken({
          id: 'live-active-owner',
          is_live: true,
          last_used_at: '2026-05-20T00:00:00Z',
          owner: { id: 'p2', name: 'Active Member', email: 'active@example.com', is_active: true }
        }),
        orgToken({
          id: 'revoked-inactive-owner',
          is_live: false,
          last_used_at: '2026-05-15T00:00:00Z',
          owner: { id: 'p1', name: 'Ex Member', email: 'ex@example.com', is_active: false }
        }),
        orgToken({
          id: 'expired-active-owner',
          is_live: false,
          last_used_at: null,
          owner: { id: 'p2', name: 'Active Member', email: 'active@example.com', is_active: true }
        })
      ],
      totals: { count: 4, live: 2, orphaned: 1, unused_90d: 0 }
    });

    const res = await listOrgTokens({ cookies });

    expect(res.forbidden).toBe(false);
    if (!res.forbidden) {
      expect(res.orphaned_ids).toEqual(['live-inactive-owner']);
    }
  });

  it('returns { forbidden: true } when the endpoint responds with 403', async () => {
    apiRequest.mockRejectedValue(Object.assign(new Error('Forbidden'), { status: 403 }));

    const res = await listOrgTokens({ cookies });

    expect(res).toEqual({ forbidden: true });
  });

  it('rethrows non-403 API errors and unexpected failures', async () => {
    const serverErr = Object.assign(new Error('Internal Server Error'), { status: 500 });
    apiRequest.mockRejectedValueOnce(serverErr);
    await expect(listOrgTokens({ cookies })).rejects.toBe(serverErr);

    const networkErr = new Error('Network failure');
    apiRequest.mockRejectedValueOnce(networkErr);
    await expect(listOrgTokens({ cookies })).rejects.toBe(networkErr);
  });
});

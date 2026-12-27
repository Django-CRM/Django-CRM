import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { getProfile } = await import('./profile.js');

function cookiesWith(values: Record<string, string> = {}) {
  return { get: (key: string) => values[key] } as any;
}

function ownProfile(over: Record<string, unknown> = {}, details: Record<string, unknown> = {}) {
  return {
    id: 'p1',
    role: 'USER',
    phone: '',
    teams: [],
    created_at: '2026-01-01T00:00:00Z',
    user_details: { name: 'Ada Lovelace', email: 'ada@example.com', last_login: null, ...details },
    lead_alerts_email: true,
    lead_alerts_push: true,
    daily_email: true,
    ...over
  };
}

function membership(id: string, name: string, role = 'USER') {
  return { role, org: { id, name } };
}

function token(over: Record<string, unknown> = {}) {
  return { id: 't', expires_at: null, revoked_at: null, ...over };
}

/** Answers each of the three requests getProfile makes. */
function respond({
  profile = ownProfile(),
  orgs = [membership('o1', 'Acme')],
  tokens = [] as Record<string, unknown>[]
}: {
  profile?: Record<string, unknown>;
  orgs?: Record<string, unknown>[];
  tokens?: Record<string, unknown>[];
} = {}) {
  apiRequest.mockImplementation(async (path: string) => {
    if (path === '/profile/') return { user_obj: profile };
    if (path === '/org/') return { profile_org_list: orgs };
    if (path === '/profile/tokens/') return { tokens };
    throw new Error(`unexpected request ${path}`);
  });
}

beforeEach(() => {
  apiRequest.mockReset();
});

describe('getProfile name', () => {
  it('splits the name at the first space into first and last', async () => {
    respond({ profile: ownProfile({}, { name: 'Ada King Lovelace' }) });
    const { profile } = await getProfile({ cookies: cookiesWith() });
    expect(profile.user_details.first_name).toBe('Ada');
    expect(profile.user_details.last_name).toBe('King Lovelace');
  });

  it('leaves the last name empty for a one-word name', async () => {
    respond({ profile: ownProfile({}, { name: 'Ada' }) });
    const { profile } = await getProfile({ cookies: cookiesWith() });
    expect(profile.user_details.first_name).toBe('Ada');
    expect(profile.user_details.last_name).toBe('');
  });

  it('uses the part of the email before the @ when there is no name', async () => {
    respond({ profile: ownProfile({}, { name: '  ', email: 'ada.l@example.com' }) });
    const { profile } = await getProfile({ cookies: cookiesWith() });
    expect(profile.user_details.first_name).toBe('ada.l');
    expect(profile.user_details.last_name).toBe('');
    expect(profile.user_details.email).toBe('ada.l@example.com');
  });
});

describe('getProfile active tokens', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-06-01T12:00:00Z'));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('counts only tokens that are neither revoked nor expired', async () => {
    respond({
      tokens: [
        token({ id: 'no-expiry' }),
        token({ id: 'expires-later', expires_at: '2026-06-02T00:00:00Z' }),
        token({ id: 'expired', expires_at: '2026-05-31T23:59:59Z' }),
        token({ id: 'expires-now', expires_at: '2026-06-01T12:00:00Z' }),
        token({ id: 'revoked', revoked_at: '2026-05-15T00:00:00Z' }),
        token({
          id: 'revoked-expires-later',
          expires_at: '2026-12-31T00:00:00Z',
          revoked_at: '2026-05-15T00:00:00Z'
        })
      ]
    });
    const { profile } = await getProfile({ cookies: cookiesWith() });
    expect(profile.active_token_count).toBe(2);
  });

  it('counts 0 when there are no tokens', async () => {
    respond({ tokens: [] });
    const { profile } = await getProfile({ cookies: cookiesWith() });
    expect(profile.active_token_count).toBe(0);
  });
});

describe('getProfile organizations', () => {
  const orgs = [membership('o1', 'Acme', 'ADMIN'), membership('o2', 'Globex')];

  it('marks the org in the org cookie as current and uses its name', async () => {
    respond({ orgs });
    const result = await getProfile({ cookies: cookiesWith({ org: 'o2' }) });
    expect(result.profile.orgs).toEqual([
      { id: 'o1', name: 'Acme', role: 'ADMIN', is_current: false },
      { id: 'o2', name: 'Globex', role: 'USER', is_current: true }
    ]);
    expect(result.org.name).toBe('Globex');
  });

  it("uses the first org's name when there is no org cookie", async () => {
    respond({ orgs });
    const result = await getProfile({ cookies: cookiesWith() });
    expect(result.profile.orgs.map((o) => o.is_current)).toEqual([false, false]);
    expect(result.org.name).toBe('Acme');
  });
});

describe('getProfile notification settings', () => {
  it('turns both lead alerts on and leaves the daily email null when the API leaves them out', async () => {
    const profile = ownProfile();
    delete (profile as Record<string, unknown>).lead_alerts_email;
    delete (profile as Record<string, unknown>).lead_alerts_push;
    delete (profile as Record<string, unknown>).daily_email;
    respond({ profile });
    const result = await getProfile({ cookies: cookiesWith() });
    expect(result.profile.lead_alerts_email).toBe(true);
    expect(result.profile.lead_alerts_push).toBe(true);
    expect(result.profile.daily_email).toBeNull();
  });

  it('reads each phone switch, on when the API leaves it out', async () => {
    respond({ profile: ownProfile({ ticket_alerts_push: false }) });
    const { profile } = await getProfile({ cookies: cookiesWith() });
    expect(profile.task_alerts_push).toBe(true);
    expect(profile.ticket_alerts_push).toBe(false);
    expect(profile.estimate_alerts_push).toBe(true);
  });

  it('keeps settings the API sends as false', async () => {
    respond({
      profile: ownProfile({ lead_alerts_email: false, lead_alerts_push: false, daily_email: false })
    });
    const result = await getProfile({ cookies: cookiesWith() });
    expect(result.profile.lead_alerts_email).toBe(false);
    expect(result.profile.lead_alerts_push).toBe(false);
    expect(result.profile.daily_email).toBe(false);
  });
});

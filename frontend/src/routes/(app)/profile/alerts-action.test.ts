import { describe, it, expect, vi, beforeEach } from 'vitest';

const apiRequest = vi.fn();
vi.mock('#lib/api-helpers.js', () => ({
  apiRequest: (...a: any[]) => apiRequest(...a)
}));

const { actions } = await import('./+page.server.js');

const LEADS = ['lead_alerts_email', 'lead_alerts_push'];

function alertsEvent(fields: string[], shown = LEADS) {
  const body = new FormData();
  for (const name of shown) body.append('shown', name);
  for (const name of fields) body.set(name, 'on');
  return {
    request: new Request('http://test/profile?/alerts', { method: 'POST', body }),
    cookies: { get: () => 'token' }
  } as any;
}

describe('profile alerts action', () => {
  beforeEach(() => {
    apiRequest.mockReset();
  });

  it('sends both switches, an unchecked one as an explicit false', async () => {
    apiRequest.mockResolvedValue({});
    await actions.alerts(alertsEvent(['lead_alerts_push']));
    expect(apiRequest.mock.calls[0][0]).toBe('/profile/');
    expect(apiRequest.mock.calls[0][1]).toMatchObject({ method: 'PATCH' });
    expect(apiRequest.mock.calls[0][1].body).toEqual({
      lead_alerts_email: false,
      lead_alerts_push: true
    });
  });

  it('sends false for both when nothing is checked', async () => {
    apiRequest.mockResolvedValue({});
    await actions.alerts(alertsEvent([]));
    expect(apiRequest.mock.calls[0][1].body).toEqual({
      lead_alerts_email: false,
      lead_alerts_push: false
    });
  });

  it('sends only the switches the page showed', async () => {
    apiRequest.mockResolvedValue({});
    await actions.alerts(alertsEvent([], ['daily_email']));
    expect(apiRequest.mock.calls[0][1].body).toEqual({ daily_email: false });
  });

  it('sends each phone switch on its own', async () => {
    apiRequest.mockResolvedValue({});
    const phone = ['task_alerts_push', 'ticket_alerts_push', 'estimate_alerts_push'];
    await actions.alerts(alertsEvent(['ticket_alerts_push'], phone));
    expect(apiRequest.mock.calls[0][1].body).toEqual({
      task_alerts_push: false,
      ticket_alerts_push: true,
      estimate_alerts_push: false
    });
  });

  it('ignores a name that is not an alert switch', async () => {
    apiRequest.mockResolvedValue({});
    await actions.alerts(alertsEvent(['daily_email', 'role'], ['daily_email', 'role']));
    expect(apiRequest.mock.calls[0][1].body).toEqual({ daily_email: true });
  });

  it('reports a refused save', async () => {
    apiRequest.mockRejectedValue(new Error('boom'));
    const result = await actions.alerts(alertsEvent([]));
    expect(result).toMatchObject({ status: 500, data: { scope: 'alerts' } });
  });
});

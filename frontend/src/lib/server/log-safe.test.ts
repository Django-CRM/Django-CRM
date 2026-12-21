import { describe, expect, it } from 'vitest';
import { describeError } from './log-safe.js';

describe('describeError', () => {
  it('returns unknown error for null and undefined', () => {
    expect(describeError(null)).toBe('unknown error');
    expect(describeError(undefined)).toBe('unknown error');
  });

  it('returns the message of an Error', () => {
    expect(describeError(new Error('connection refused'))).toBe('connection refused');
  });

  it('returns a thrown string as is', () => {
    expect(describeError('plain failure')).toBe('plain failure');
  });

  it('prefers response.status over status', () => {
    const err = { message: 'failed', response: { status: 502 }, status: 500 };

    expect(describeError(err)).toBe('failed status=502');
  });

  it('uses status when response.status is absent', () => {
    expect(describeError({ message: 'failed', status: 404 })).toBe('failed status=404');
  });

  it('adds code only when it is a non-empty string', () => {
    expect(describeError({ message: 'failed', code: 'ECONNRESET' })).toBe('failed code=ECONNRESET');
    expect(describeError({ message: 'failed', code: '' })).toBe('failed');
    expect(describeError({ message: 'failed', code: 500 })).toBe('failed');
  });

  it('never includes authorization headers or request bodies', () => {
    const err = {
      message: 'Request failed with status code 401',
      code: 'ERR_BAD_REQUEST',
      response: { status: 401 },
      config: {
        headers: { Authorization: 'Bearer secret-token' },
        data: 'refresh=secret-refresh'
      }
    };

    const line = describeError(err);

    expect(line).toBe('Request failed with status code 401 status=401 code=ERR_BAD_REQUEST');
    expect(line).not.toContain('secret-token');
    expect(line).not.toContain('secret-refresh');
  });
});

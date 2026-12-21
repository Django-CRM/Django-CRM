import { describe, it, expect } from 'vitest';
import { describeError } from './log-safe.js';

describe('describeError', () => {
  it('returns "unknown error" for null and undefined', () => {
    expect(describeError(null)).toBe('unknown error');
    expect(describeError(undefined)).toBe('unknown error');
  });

  it('uses an Error message and a thrown string as-is', () => {
    expect(describeError(new Error('boom'))).toBe('boom');
    expect(describeError('plain failure')).toBe('plain failure');
  });

  it('prefers response.status over status', () => {
    const err = Object.assign(new Error('bad gateway'), {
      response: { status: 502 },
      status: 400
    });
    expect(describeError(err)).toBe('bad gateway status=502');
  });

  it('falls back to status when there is no response', () => {
    const err = Object.assign(new Error('forbidden'), { status: 403 });
    expect(describeError(err)).toBe('forbidden status=403');
  });

  it('adds code only when it is a non-empty string', () => {
    const withCode = Object.assign(new Error('timed out'), { code: 'ECONNABORTED' });
    expect(describeError(withCode)).toBe('timed out code=ECONNABORTED');

    const emptyCode = Object.assign(new Error('timed out'), { code: '' });
    expect(describeError(emptyCode)).toBe('timed out');

    const numericCode = Object.assign(new Error('timed out'), { code: 42 });
    expect(describeError(numericCode)).toBe('timed out');
  });

  it('never leaks axios request headers or body into the log line', () => {
    const axiosError = Object.assign(new Error('Request failed with status code 401'), {
      config: {
        headers: { Authorization: 'Bearer secret-token' },
        data: 'refresh=secret-refresh'
      },
      response: { status: 401 }
    });
    const line = describeError(axiosError);
    expect(line).toContain('401');
    expect(line).not.toContain('secret-token');
    expect(line).not.toContain('secret-refresh');
    expect(line).not.toContain('Bearer');
  });
});

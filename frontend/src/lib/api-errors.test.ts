import { describe, expect, it } from 'vitest';

import { apiErrorBody, apiStatus, firstMessage } from '#lib/api-errors.js';

describe('apiStatus', () => {
  it('reads the status of a thrown error reply', () => {
    const err = Object.assign(new Error('Not found'), { status: 404, body: {} });
    expect(apiStatus(err)).toBe(404);
  });

  it('reads a plain test double the same way', () => {
    expect(apiStatus({ status: 403 })).toBe(403);
  });

  it('ignores a status that is not a number', () => {
    expect(apiStatus({ status: '404' })).toBeUndefined();
    expect(apiStatus({ status: null })).toBeUndefined();
  });

  it('is undefined for a failure with no status', () => {
    expect(apiStatus(new TypeError('fetch failed'))).toBeUndefined();
    expect(apiStatus('boom')).toBeUndefined();
  });

  it('is undefined for a missing error', () => {
    expect(apiStatus(null)).toBeUndefined();
    expect(apiStatus(undefined)).toBeUndefined();
  });
});

describe('apiErrorBody', () => {
  it('returns an object body as it is', () => {
    const body = { detail: 'Not found.', code: 'not_found' };
    expect(apiErrorBody({ status: 404, body })).toBe(body);
  });

  it('ignores a body that is not an object', () => {
    expect(apiErrorBody({ status: 502, body: '<html>Bad Gateway</html>' })).toBeUndefined();
    expect(apiErrorBody({ status: 500, body: null })).toBeUndefined();
  });

  it('is undefined when there is no body or no error', () => {
    expect(apiErrorBody({ status: 500 })).toBeUndefined();
    expect(apiErrorBody(new Error('boom'))).toBeUndefined();
    expect(apiErrorBody(null)).toBeUndefined();
    expect(apiErrorBody(undefined)).toBeUndefined();
  });
});

describe('firstMessage', () => {
  it('takes the first entry of a list', () => {
    expect(firstMessage(['This field is required.', 'Second.'])).toBe('This field is required.');
    expect(firstMessage([])).toBeUndefined();
  });

  it('returns a single value unchanged', () => {
    expect(firstMessage('Invalid email.')).toBe('Invalid email.');
    const nested = { email: ['Invalid email.'] };
    expect(firstMessage(nested)).toBe(nested);
    expect(firstMessage(undefined)).toBeUndefined();
  });
});

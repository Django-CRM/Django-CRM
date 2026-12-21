import { describe, expect, it } from 'vitest';
import { generateCodeChallenge, generateCodeVerifier, generateState } from '#lib/utils/pkce.js';

const BASE64_URL_ALPHABET = /^[A-Za-z0-9_-]+$/;

describe('generateCodeChallenge', () => {
  it('matches the RFC 7636 Appendix B example', async () => {
    const verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk';

    expect(await generateCodeChallenge(verifier)).toBe(
      'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM'
    );
  });

  it('is the same for the same verifier and has no padding', async () => {
    const first = await generateCodeChallenge('some-verifier');
    const second = await generateCodeChallenge('some-verifier');

    expect(first).toBe(second);
    expect(first).toMatch(BASE64_URL_ALPHABET);
    expect(first).toHaveLength(43);
  });
});

describe('generateCodeVerifier', () => {
  it('is 43 base64url characters with no padding', () => {
    const verifier = generateCodeVerifier();

    expect(verifier).toHaveLength(43);
    expect(verifier).toMatch(BASE64_URL_ALPHABET);
    expect(verifier).not.toContain('=');
  });

  it('differs between calls', () => {
    expect(generateCodeVerifier()).not.toBe(generateCodeVerifier());
  });
});

describe('generateState', () => {
  it('is 22 base64url characters with no padding', () => {
    const state = generateState();

    expect(state).toHaveLength(22);
    expect(state).toMatch(BASE64_URL_ALPHABET);
    expect(state).not.toContain('=');
  });

  it('differs between calls', () => {
    expect(generateState()).not.toBe(generateState());
  });
});

import { describe, expect, it } from 'vitest';
import { demoLoginOn } from './demo-login.js';

describe('demoLoginOn', () => {
  it('is on only when asked for by name', () => {
    expect(demoLoginOn({ DEMO_LOGIN: 'true', NODE_ENV: 'development' })).toBe(true);
    expect(demoLoginOn({ DEMO_LOGIN: 'true' })).toBe(true);
  });

  it('is off by default and for any other value', () => {
    expect(demoLoginOn({})).toBe(false);
    expect(demoLoginOn({ DEMO_LOGIN: 'false' })).toBe(false);
    expect(demoLoginOn({ DEMO_LOGIN: '1' })).toBe(false);
  });

  it('is off in production whatever the flag says', () => {
    expect(demoLoginOn({ DEMO_LOGIN: 'true', NODE_ENV: 'production' })).toBe(false);
  });
});

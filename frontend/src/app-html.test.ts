import { readFileSync } from 'node:fs';
import { expect, it } from 'vitest';

/** One without it is refused by the policy in vite.config.js, without a word on the page. */
it('every inline script in the page shell carries the nonce', () => {
  const shell = readFileSync('src/app.html', 'utf8');
  const scripts = shell.match(/<script[^>]*>/g) ?? [];
  expect(scripts.length).toBeGreaterThan(0);
  for (const script of scripts) expect(script).toContain('nonce="%sveltekit.nonce%"');
});

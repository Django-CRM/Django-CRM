import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { isTokenPage, redactTokens } from './public-links.js';

const PAGES: [string, boolean][] = [
  ['/login/verify', true],
  ['/portal/invoice/SECRET', true],
  ['/portal/estimate/SECRET', true],
  ['/csat/SECRET', true],
  ['/book/change/SECRET', true],
  ['/book/some-person', false],
  ['/login', false],
  ['/portal/cases', false],
  ['/invoices/1', false],
  ['/org', false]
];

describe('a page whose address is a credential', () => {
  it.each(PAGES)('%s: %s', (path, expected) => {
    expect(isTokenPage(path)).toBe(expected);
  });

  it('is the same list in app.html, which decides whether Google is loaded', () => {
    const html = readFileSync(new URL('../app.html', import.meta.url), 'utf8');
    const source = html.match(/!\/(.+)\/\.test\(\s*location\.pathname/)?.[1];
    expect(source).toBeDefined();
    const inPage = new RegExp(source as string);
    for (const [path, expected] of PAGES) expect(inPage.test(path), path).toBe(expected);
    expect(html).not.toMatch(/<script[^>]+googletagmanager/);
  });
});

describe('redactTokens', () => {
  it.each([
    [
      'https://a.test/login/verify?token=SECRET&x=1',
      'https://a.test/login/verify?token=[Filtered]&x=1'
    ],
    ['GET /portal/invoice/SECRET/__data.json', 'GET /portal/invoice/[Filtered]/__data.json'],
    ['/portal/estimate/SECRET?/accept', '/portal/estimate/[Filtered]?/accept'],
    ['/csat/SECRET?rating=5', '/csat/[Filtered]?rating=5'],
    [
      'http://api/api/public/estimate/SECRET/pdf/',
      'http://api/api/public/estimate/[Filtered]/pdf/'
    ],
    ['/book/change/SECRET/__data.json', '/book/change/[Filtered]/__data.json'],
    [
      'http://api/api/public/booking/manage/SECRET/move/',
      'http://api/api/public/booking/manage/[Filtered]/move/'
    ],
    ['http://api/api/public/calendar/SECRET.ics', 'http://api/api/public/calendar/[Filtered]'],
    [
      'http://api/api/public/daily-email/unsubscribe/SECRET/',
      'http://api/api/public/daily-email/unsubscribe/[Filtered]/'
    ],
    [
      'http://api/api/public/email/unsubscribe/SECRET/',
      'http://api/api/public/email/unsubscribe/[Filtered]/'
    ],
    ['/book/some-person', '/book/some-person'],
    ['?token=SECRET', '?token=[Filtered]'],
    ['token=SECRET', 'token=[Filtered]'],
    ['/csat/[token]', '/csat/[token]'],
    ['/leads?search=tokens', '/leads?search=tokens']
  ])('%s', (from, to) => {
    expect(redactTokens(from)).toBe(to);
  });

  it('reaches every level, and leaves the rest as it was', () => {
    const working: Record<string, unknown> = {};
    working.self = working;
    const at = { request: { url: '/csat/SECRET' }, spans: [{ data: { n: 1, u: '/csat/SECRET' } }] };
    const out = redactTokens({ ...at, none: null, sdkProcessingMetadata: working });
    expect(JSON.stringify({ r: out.request, s: out.spans })).not.toContain('SECRET');
    expect(out.spans[0].data.n).toBe(1);
    expect(out.none).toBeNull();
    expect(out.sdkProcessingMetadata).toBe(working);
  });
});

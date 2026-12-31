import { describe, expect, it } from 'vitest';
import { EXAMPLES, mailtoHref } from './email-templates.js';

describe('mailtoHref', () => {
  it('opens a blank email with the address alone', () => {
    expect(mailtoHref({ to: 'a+b@x.com', subject: '', body: '' })).toBe('mailto:a%2Bb@x.com');
  });

  it('carries the subject and message, with CRLF line breaks', () => {
    const href = mailtoHref({ to: 'a@x.com', subject: 'Q & A?', body: 'Hi\n\n50% #1' });
    expect(href).toBe('mailto:a@x.com?subject=Q%20%26%20A%3F&body=Hi%0D%0A%0D%0A50%25%20%231');
  });

  it('copies the email log address when there is one', () => {
    const blank = { to: 'a@x.com', subject: '', body: '' };
    expect(mailtoHref(blank, 'me-1@in.x.com')).toBe('mailto:a@x.com?bcc=me-1%40in.x.com');
    expect(mailtoHref(blank, null)).toBe('mailto:a@x.com');
  });

  it('cannot be given extra recipients through the address or the subject', () => {
    const href = mailtoHref({ to: 'a@x.com?cc=b@y.com', subject: 'x&bcc=c@z.com', body: '' });
    expect([...new URL(href).searchParams.keys()]).toEqual(['subject']);
  });
});

it('the examples use only fields the API fills in', () => {
  const known = ['%first_name%', '%org_name%', '%my_name%'];
  for (const e of EXAMPLES) {
    for (const token of `${e.subject} ${e.body}`.match(/%\w+%/g) ?? []) {
      expect(known).toContain(token);
    }
  }
});

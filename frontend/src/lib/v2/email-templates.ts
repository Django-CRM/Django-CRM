/**
 * Email templates, browser-safe: the `mailto:` link for one that the API has
 * filled in, and the examples an empty settings page offers. The API calls
 * are `#lib/server/v2/email-templates.js`.
 */
import type { components } from '#lib/api-schema.js';

type FilledEmail = components['schemas']['FilledEmail'];

/**
 * `body` is what `mailto:` calls the text; line breaks have to be CRLF. `bcc`
 * is the writer's email log address, when they have one.
 */
export function mailtoHref(
  { to, subject, body }: Pick<FilledEmail, 'to' | 'subject' | 'body'>,
  bcc: string | null = null
) {
  const parts = [
    bcc ? `bcc=${encodeURIComponent(bcc)}` : '',
    subject ? `subject=${encodeURIComponent(subject)}` : '',
    body ? `body=${encodeURIComponent(body.replace(/\r?\n/g, '\r\n'))}` : ''
  ].filter(Boolean);
  const address = encodeURIComponent(to).replace(/%40/g, '@');
  return `mailto:${address}${parts.length ? `?${parts.join('&')}` : ''}`;
}

export const EXAMPLES = [
  {
    name: 'Introduce yourself',
    subject: 'Hello from %org_name%',
    body: 'Hi %first_name%,\n\nI am %my_name% from %org_name%. Thank you for your interest.\n\nWhen would be a good time for a short call this week?\n\n%my_name%'
  },
  {
    name: 'Follow up',
    subject: 'Following up',
    body: 'Hi %first_name%,\n\nI wanted to check whether you had any questions after we last spoke.\n\nI am happy to help with anything you need to decide.\n\n%my_name%'
  },
  {
    name: 'Thank you',
    subject: 'Thank you',
    body: 'Hi %first_name%,\n\nThank you for your time today. I will send what we discussed shortly.\n\n%my_name%'
  }
];

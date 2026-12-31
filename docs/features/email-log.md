# Email log

Emails you send from your own mail app can appear on the lead or contact you sent them to, without
typing anything in. New in django-crm 1.73.0. The API is [Email log](../api/email-log.md).

## Turning it on

1. Open **Profile**, then **Email log**, on the web or the phone.
2. Select **Get my address**.

The address is yours alone. When you press **Email** on a lead or a contact, it is already filled in
as Bcc. In your own mail app, add it to Bcc yourself, so the customer does not see it.

## What gets logged

- **An email you send** is logged on each lead and contact in To or Cc, as an outgoing email. On a
  lead it counts as the first response. On a contact it is also linked to their company and their
  open deal, when there is exactly one.
- **An email you received**: forward it to the address, and it is logged as an incoming email from the
  person who wrote it.

The subject and the text are kept, up to 10,000 characters, without the older messages quoted below.
Attachments are not kept. An email that arrives twice is logged once.

## What is ignored

- Mail that was not sent from the address you sign in with.
- Mail to people who are not a lead or a contact you can open. Nobody is added.
- Your colleagues, when they are in To or Cc.
- Automatic replies, and mail marked as spam.

The page says when the last email arrived and, if it was not logged, why.

## Who sees them

Everyone who can open the lead or contact. You or an admin can delete one from the page it is on.

## Replacing it, or turning it off

Either one stops the address at once. What it has logged stays. Replace it if somebody else has got
hold of it.

## On your own server

The server needs [generated addresses](../integrations/inbound-email.md#generated-addresses) set up.
Without them the page says that email cannot be received.

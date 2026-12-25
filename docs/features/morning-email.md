# Morning email

New in django-crm 1.56.0. A short email with what you have to do today, sent in the morning on days
when there is something.

## What is in it

- **Tasks** that are not finished and are due today, or fell due in the last seven days.
- **Leads** whose next follow-up date is today and that are not closed or converted.

Only your own: assigned to you, or made by you and assigned to nobody. Sample records are left out.
The first ten are listed, each with a link that opens it, and the rest are counted.

Work more than seven days late is not in the email, so it does not repeat forever. It stays on the
Today page.

## When it comes

Between 8:00 and 11:00 in your organization's time zone (**Settings**, then **Organization**), once
a day. If nothing is due, no email is sent. There is none on the day you join.

If you belong to two organizations, each sends its own.

## Turning it on or off

- On the web, open **your profile** and tick or clear **Morning email** under **Alerts**, then press
  **Save alerts**.
- On the phone, open your profile and use the **Morning email** switch.
- Or press **Turn it off** at the end of the email. You do not need to sign in.

It is on for everyone who joins an organization after the upgrade to 1.56.0. Members from before
that start with it off.

## For server owners

- It needs outgoing email and the scheduler, or
  [`send_daily_emails`](../reference/management-commands.md#send_daily_emails) run once an hour.
- The link that turns it off is on your API's address, `DOMAIN_NAME`.

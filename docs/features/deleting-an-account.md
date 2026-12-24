# Deleting an account

Anyone can delete their own BottleCRM account, on the web or in the phone app. It is deactivated for
30 days first, so there is time to change your mind.

## How to delete it

Open **Profile**, choose **Delete account**, check what happens to each organization, type `DELETE`
and confirm. Someone who belongs to no organization finds **Delete account** on the page that lists
their organizations.

You are signed out everywhere at once and get an email with the date the account will be deleted.

## Changing your mind

Sign in as usual within the 30 days. Instead of opening the app, BottleCRM shows the deletion date
and a **Restore my account** button, which puts everything back and signs you in.

Two things need switching back on by hand after a restore: automation rules and webhooks that were
paused because the person who made them left.

## What happens to each organization

| You are | What happens |
| --- | --- |
| One of several people, and not the only admin | You leave. The organization stays as it is. |
| The only person in it | It is deactivated with you and deleted with your account, with all its records and files. |
| The only admin, with other members | You choose first: make someone else an admin, or delete the organization for everybody. |

If you delete an organization that has other members, each of them gets an email with the date. They
can keep using it for the 30 days, to save what they need. If you restore your account, the
organization stays too and they are told.

While an organization is deactivated it creates no recurring invoices, sends no payment reminders,
and its web forms and lead capture addresses stop accepting enquiries.

## What is deleted after 30 days

- Your name, email address, phone numbers, address and photo.
- Your sign-in sessions, API tokens, calendar feed, saved views, notifications and registered phones.
- Every organization that goes with your account, with its records and files.

## What is kept

- In organizations that stay, the work you did. It belongs to the organization, and is shown under
  the name "Deleted user".
- Anything people typed, such as a note that mentions you by name.
- Security log entries, without your name, email or IP address.

You can sign up again with the same email address later. It is a new account with nothing in it.

## For server owners

- Accounts whose 30 days are over are deleted by a daily scheduled task, or by
  [`purge_deleted_accounts`](../reference/management-commands.md#purge_deleted_accounts) if you do
  not run the scheduler.
- A superuser or staff account cannot be deleted this way. Remove it on the server.
- Backups keep deleted data until they expire. How long that is, is up to you.
- The endpoints are described under
  [Authentication](../api/authentication.md#deleting-an-account).

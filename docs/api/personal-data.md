# Personal data: export and erase

From 1.52.0 an admin can download everything the organization holds about one person, or erase it,
to answer a data protection request such as a GDPR one.

## Export

In the apps it is **Export personal data** on a contact's or lead's page: in the side panel on the
web, at the end of the record on the phone.

`GET /api/contacts/{id}/personal-data/` and `GET /api/leads/{id}/personal-data/` answer with a ZIP:

- **`data.json`**: every record below, with a list for each kind.
- **`files/`**: the files attached to the person and to their tickets.

## What is in it

- Every contact and lead with the same email address, custom fields included, whichever you start
  from. A linked contact and lead with the same phone number count as one person too.
- Calls, meetings, emails and messages logged with them, and emails sent to them.
- Their tickets, with every comment, email, survey answer and file.
- Deals, tasks, invoices, estimates, recurring invoices and orders linked to them.
- Web form submissions and webhook enquiries, with the IP address a form was sent from.
- Comments, change history and activity on the contact or lead, and what converting the lead moved
  to its account.
- Customer portal sign-ins, with their IP address.

Records of a switched-off module are included, because the organization still holds them.

## What is not

- Secrets: private invoice and estimate links, survey links and portal sign-in codes.
- Records of custom objects and installed apps.
- Records that only mention the person in their text, or are linked to their account and not to them.
- Files past 200 MB in all, and files missing from storage. `data.json` still names them under
  `files`, with a null `path`; send those yourself.

!!! warning
    Tickets, comments and emails can name other people, and internal comments are included. Check
    the export before you send it to anyone.

## Who may use it

Admins only; anyone else gets a `403`, and so does a connected app. A scoped token needs `*:read`.
A record in another organization, or none at all, is a `404`. Each export is written to the
[audit log](audit-log.md) as `PERSON_EXPORTED` with the record's id, not the person's name.

The file is built while you wait, so a person with many large files can take a while.

## Erase

**Erase personal data** is below the export button, on the web and the phone. Export first if you
owe the person a copy: erasing cannot be undone. What the
[recycle bin](../features/recycle-bin.md) holds is not in an export, and is erased with the rest.

`POST /api/contacts/{id}/personal-data/` or `POST /api/leads/{id}/personal-data/` with
`{"confirm": "ERASE"}` erases the same person the export finds. The answer counts what was kept:

```json
{"error": false, "kept": {"tickets": 1, "shared_tickets": 0, "deals": 1, "tasks": 0,
 "invoices": 3, "estimates": 0, "recurring_invoices": 0, "orders": 0}}
```

**Deleted:** the contacts and leads, with their comments, files, logged calls and emails, form
submissions, webhook enquiries, customer portal sign-ins, history, activity and notifications. The
stored files go too.

**Kept without the person:**

- A ticket that is only theirs keeps its logged hours, dates, status and rating. Its title,
  description, comments, emails and files go.
- A ticket shared with other people stays, without this person's comments and emails.
- Accounts, deals and tasks stay. The person's full name, email address and phone number are
  replaced with "Erased" in their text, comments and history, and an account loses contact details
  that were the person's own.

**Kept as they are:** invoices, estimates, recurring invoices and orders, because tax law makes
companies keep them.

An active recurring invoice stops the erasure with a `400`, since it would go on emailing the
person. Stop it first. A wrong or missing `confirm` is a `400` as well.

Not reached, so check these yourself:

- Records of custom objects and installed apps.
- Text that names the person in some other way, such as by first name only, or on a record that is
  not linked to them.
- Database backups, email already sent, and anything a connected app has copied. A webhook for the
  deletion is still sent, with the record's id and no name, email or phone.

Only an admin may erase. A scoped token needs `*:read` and `*:write`. The [audit log](audit-log.md)
keeps `PERSON_ERASED` with the record's id, not the name.

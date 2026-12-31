# Email templates

The emails people send often to a lead or a contact. Routes are in
`backend/email_templates/urls.py`, views in `backend/email_templates/views.py` and the fields in
`backend/email_templates/fields.py`. Every route needs `(IsAuthenticated, HasOrgContext)`. For what
people see, read [Email templates](../features/email-templates.md).

Nothing here sends an email. A client opens the filled-in text in the person's own mail app.

## List, and fill in

`GET /api/email-templates/` returns the shared templates and the caller's own:

```json
{
  "results": [
    {
      "id": "8f1c...",
      "name": "First hello",
      "subject": "Hello from %org_name%",
      "body": "Hi %first_name%,",
      "shared": true,
      "can_edit": false,
      "filled": null,
      "created_at": "2026-12-31T08:00:00Z",
      "updated_at": "2026-12-31T08:00:00Z"
    }
  ],
  "fields": [{"token": "%first_name%", "resolves": "Their first name"}],
  "can_share": false,
  "log_address": null
}
```

Add `lead=<id>` or `contact=<id>` and `filled` holds each template for that person: `to`, `subject`,
`body`, and `missing`, the fields that had no value and were left empty. A record the caller cannot
open answers `404`. A token also needs `leads:read` or `contacts:read` for this.

`log_address` is the caller's own [email log address](email-log.md), for the client to add as Bcc, or
`null` without one. A token always gets `null`.

## Create, update, delete

`POST /api/email-templates/` creates one. `PATCH` and `DELETE /api/email-templates/{id}/` change and
remove it; removing is permanent.

| Field | Type | Notes |
| --- | --- | --- |
| `name` | string, max 100 | Required |
| `subject` | string, max 200 | May be empty |
| `body` | text, max 2000 | Required |
| `shared` | boolean | Defaults `false`. Only an admin may set it |

A `%field%` that does not exist is a `400`. Changing a shared template without being an admin is a
`403`. Somebody else's own template is a `404`, like an id that does not exist.

Tokens use the `email-templates:read` and `email-templates:write` scopes.

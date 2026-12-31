# Email log

A member's private address that logs their own email. The view is
`backend/common/views/email_log_views.py`, and what arrives is handled in
`backend/cases/inbound/personal.py`. For what people see, read
[Email log](../features/email-log.md).

`/api/profile/email-log/` manages the caller's own address and nobody else's. Like the
[calendar feed](tasks.md#calendar-feed), it refuses every token and the org API key: the address keeps
working after the token that made it is revoked.

| Method | Does | Response |
| --- | --- | --- |
| `GET` | Reads it | `200` |
| `POST` | Makes the address, or replaces it. The old one stops working | `201`, or `400` when the server has no `INBOUND_EMAIL_DOMAIN` |
| `DELETE` | Turns it off | `200` |

Each answers:

```json
{
  "available": true,
  "address": "acme-homes-k3x9q2m4p7wa@in.example.com",
  "last_received_at": "2026-12-31T08:00:00Z",
  "last_problem": null
}
```

`last_problem` says why the last email was not logged: `not_owner` (not sent from the member's sign-in
address), `no_match` (nobody it was sent to is a lead or contact they can open) or `other`.

## What is stored

The address is an `InboundMailbox` with `creates` `log` and an `owner`. It is left out of
`/api/cases/mailboxes/`, and `log` is refused there. It takes mail through the
[catch-all webhook](../integrations/inbound-email.md#generated-addresses), under the same
[limits](../integrations/inbound-email.md#limits-and-filtering), whichever modules are on.

Each match becomes an [interaction](interactions.md) with `kind` `email` and `origin` `email_log`. The
`EmailMessage` row keeps no sender, subject or text.

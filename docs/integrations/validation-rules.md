# Validation rules

A validation rule stops a record from being saved until it is right, and says why in your own
words: a close date before a deal reaches Negotiation, or a phone number or email on every lead.

Org admins manage them under **Settings, Validation rules**, on the web and in the phone app.

## What a rule is

A rule describes the record you do **not** want. When a save would leave the record looking like
that, the save is refused with the rule's message.

| Part | Meaning |
| --- | --- |
| `name` | What the rule is called in Settings. |
| `object_key` | The record type: `lead`, `contact`, `account`, `deal`, `ticket` or `task`. Fixed once the rule exists. |
| `match` | `all` (every condition holds) or `any` (at least one does). |
| `conditions` | One to 20 `{"field", "op", "value"}` checks, with the same fields and operators as [automation rules](automation.md#conditions). |
| `message` | What the person sees, up to 200 characters. |
| `field` | The field the message is about, or empty for the whole record. |
| `is_active` | Whether the rule is checked. |
| `problem` | Read only. Why a rule is being skipped, or `null`. |

For example, to ask for a phone number or an email on every lead, match **all** of: Phone is empty,
Email is empty.

People fields (assignees and teams) cannot be used, because a record's people are stored just after
the record itself. Custom objects are not covered. An organization can have up to 50 rules for each
record type.

## When rules are checked

- **A new record** is checked against every active rule for its type.
- **An edit** is checked only against the rules that read a field it changed. A record saved before
  the rule existed can still be edited, until somebody touches a field the rule is about.

This covers the web app, the phone app, the API, bulk actions, CSV imports, moving a card on a
board, and changes made by automation rules. In a bulk action or an import, the records that break
a rule are left out and named, and the rest go through.

Rules never refuse what arrives from outside or what the system does by itself: web forms, inbound
email, the customer portal, scheduled jobs, merging and unmerging, sample data, and erasing a
person's data. A customer's message is never lost to a rule they cannot see.

A rule that uses a field or a module that is no longer there is skipped, so it cannot block
everybody. Settings shows it as **Not checked** with the reason.

## API

| Endpoint | Methods |
| --- | --- |
| `/api/automation/validation-rules/` | GET, POST |
| `/api/automation/validation-rules/{id}/` | GET, PATCH, DELETE |

Only org admins can use these, from a signed-in session. Like the rest of `/api/automation/`, they
refuse personal access tokens and the org API key.

A save that breaks a rule, on any endpoint, answers `400`:

```json
{
  "error": true,
  "code": "validation_rule",
  "message": "Add a phone number before saving.",
  "errors": {"phone": ["Add a phone number before saving."]}
}
```

`message` joins the messages of every rule the save broke. In `errors`, a custom field sits under
`custom_fields`, and a rule about the whole record under `non_field_errors`.

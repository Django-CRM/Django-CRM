# Calculated fields

A calculated field is a custom field nobody types in. An admin writes a formula once, and
BottleCRM works out the value on every record: a deal's amount times its chance of closing, the days
a ticket stayed open, or "Over" when a project's hours pass its budget.

Org admins add them under **Settings, Custom fields**, on the web and in the phone app, by choosing
the type **Calculated (formula)**. They work on every record type that takes custom fields: leads,
contacts, accounts, deals, tickets, tasks, projects, invoices, estimates and recurring invoices.
Custom objects do not have them yet.

## Writing a formula

Put a field's key in braces. **Add a field** lists what the record offers and puts the chosen one in.

| Formula | Gives |
| --- | --- |
| `{amount} * {probability} / 100` | A deal's weighted value |
| `{closed_on} - {created_at}` | Days from creation to closing |
| `{due_date} + 14` | Two weeks after the due date |
| `IF({budget_hours} > 40, "Large", "Small")` | One text or the other |
| `{first_name} & " " & {last_name}` | Joined text |

- **Numbers**: `+ - * /`, brackets, `ROUND(number, places)`, `ABS`, `MIN` and `MAX`.
- **Dates**: a date plus or minus a number of days is a date, and one date minus another is a number
  of days. `created_at` is the day in the organization's timezone. `MIN` and `MAX` take dates too.
- **Text**: in double quotes, joined with `&`.
- **Conditions**: `= <> < > <= >=`, `AND`, `OR`, `NOT`, `ISBLANK`, `TRUE`, `FALSE` and
  `IF(condition, then, otherwise)`.

A choice, such as a status or a dropdown, is read as the value it is stored as. The editor lists
those values, for example `{status} = "Closed"` on a ticket.

A formula can read the record's own fields and its other custom fields. It cannot read another
calculated field, a linked record, the people on the record, or today's date: the value is kept
between saves, so one built on today would be wrong tomorrow.

A formula that cannot work, such as adding text to a date, is refused when it is saved, with the
reason. It can be up to 1,000 characters long, and a record type can have up to 20 calculated fields.

## The result

The formula decides whether the field holds a number, text, a date or a checkbox. A missing value, a
division by zero, or a number too large to keep leaves the field empty. An amount is in the record's
own currency and is shown as a plain number.

It is worked out every time a record is saved, however it was saved, and when the formula changes,
every existing record is brought up to date in the background. That needs the Celery worker, takes a
moment on a large list, and does not count as an edit: no history, automation or webhook.

Everywhere else it behaves like any custom field: it shows on the record, filters lists, and can be
read by [automation rules](../integrations/automation.md),
[validation rules](../integrations/validation-rules.md) and [lead scoring](lead-scoring.md). Nothing
can set it: forms leave it out, and a value sent to the API is ignored.

## Changing one

The formula can change as long as it keeps giving the same type of result. For another type, add a
new field. A typed custom field cannot become a calculated one, or the other way round.

Turning a calculated field off stops the work and keeps the last values. Turning off a field that a
formula reads changes nothing for the formula: it keeps reading the values already stored.

## API

`/api/custom-fields/` takes a `formula` when a field is created or changed. Leave out `field_type`
with it: the reply says which type the result has. `is_required` is refused on a calculated field.

`GET /api/custom-fields/formula-fields/` (admins only) lists the fields a formula may read, each with
its `target_model`, `key`, `label`, `type` and, for a choice, its stored `values`.

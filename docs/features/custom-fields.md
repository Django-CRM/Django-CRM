# Custom fields

A custom field is a field an admin adds to a record type without code: a lead's budget band, a
ticket's site code, a deal's contract length. Its value is saved on each record beside the fields
the record shipped with, and the record's forms and pages treat it like any other field.

Admins add them under **Settings, Custom fields**. Any of ten record types can take them: leads,
contacts, accounts, deals, tickets, tasks, projects, invoices, estimates and recurring invoices.
A record type whose module is switched off is not offered. The code is
`backend/common/custom_fields.py` (validation) and `CustomFieldDefinition` in
`backend/common/models.py`; the API is `/api/custom-fields/` in the
[endpoint index](../api/endpoint-index.md).

## The field

| Field | Notes |
| --- | --- |
| Record type | The one record type the field is on. Fixed after creation |
| Key | How the value is stored and filtered: a lowercase slug of a-z, 0-9 and _. Fixed after creation |
| Label | What a person reads on the form and on the record |
| Type | Text, Long text, Number, Dropdown, Date, Checkbox, or Calculated (formula) |
| Choices | Dropdown fields only: one or more label and value pairs. The value is what is stored |
| Order | Where the field sits among the record's own fields |
| Required | Refuses a save that leaves the field empty. Binds new writes only, so older records may still be empty |
| Filterable | Marks the field as one meant to narrow a list. A list takes `cf_<key>` for any active field |
| Active | Whether the field is on. See "Turning a field off" below |

What each type is for:

| Type | Holds | Use it for |
| --- | --- | --- |
| Text | One line of text | A name, a code |
| Long text | Several lines of text | Notes that do not fit on one line |
| Number | A number | A count, an amount |
| Dropdown | One of the field's choices | A small closed list, such as a band or a region |
| Date | A date | A date the record does not already carry |
| Checkbox | True or false | A yes or no fact |
| Calculated (formula) | Worked out by the server | See [Calculated fields](calculated-fields.md) |

A calculated field is the one type nobody types in. It is covered on its own page,
[Calculated fields](calculated-fields.md).

## Changing a field

The record type, the key and the type are fixed once the field is created. Values live in each
record's `custom_fields` under the key and are read by the type, so changing any of the three
would orphan the saved values or read them as the wrong kind. For a different shape, add a new
field and turn the old one off.

The label, the choices, the order, the Required and Filterable boxes and the formula can all
change afterwards. Relabelling a choice keeps the value already stored for it.

## Turning a field off

The delete action turns a field off; it does not delete the field or its values. Its box leaves
the record's forms and pages, its `cf_<key>` filter stops being read, and the API stops accepting
writes to it. The settings page keeps listing it, dimmed, and every record keeps the value it
already had (the record's `custom_fields` in the API reply still carries it). Turn on brings the
same field back with its values.

## Where the values show up

- **Forms:** the new and edit forms of the record type show the field after the record's own
  fields, and a Required field is refused on save while it is empty.
- **Record pages:** the record's page shows each value, read-only, in the field's order.
- **Filters:** the list APIs take `cf_<key>=<value>` for the lists that have custom fields (leads,
  contacts, accounts, deals, tickets and the tickets you watch, tasks, invoices, estimates and
  recurring invoices); the value is parsed by the field's type. Details are in the API
  [conventions](../api/conventions.md). Only active fields count, so a saved view on a field
  later turned off still opens.
- **Reports:** a report takes the list's own filters, custom-field filters included, but custom
  fields are not offered to group by or to add up.
- **Exports:** the CSV exports have a fixed set of columns and do not include custom fields.
- **Imports:** the CSV imports cannot set a custom field. If the org requires a custom field on
  leads, accounts or deals, the whole file for that record type is refused, because the create API
  would refuse the record.

Automation rules, validation rules and lead scoring read the org's active custom fields too:
[Automation rules](../integrations/automation.md) lists them under `custom_fields.<key>`.

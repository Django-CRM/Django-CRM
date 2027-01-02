# Change history

Every lead, contact, account, deal, ticket, task and invoice keeps a history of its own changes: who
or what changed a field, when, and the value before and after. On the web and in the phone app it is
**Change history**, at the end of the record's page.

`GET /api/activities/history/{object}/{id}/` reads it, newest first. `object` is `lead`, `contact`,
`account`, `deal`, `ticket`, `task` or `invoice`.

| Parameter | Does |
| --- | --- |
| `field` | Only changes of this field, by its name in `fields` |
| `offset` | The `next` of the page before; a page holds 20 entries |

```json
{
  "results": [
    {
      "id": "5f0c1c5e-0d0e-4a43-9d0c-3b8a3b1f6a11",
      "created_at": "2026-12-23T09:14:00Z",
      "actor": "Sam",
      "source": "person",
      "source_name": "",
      "changes": [
        {"field": "status", "label": "Status", "type": "text", "old": "Assigned", "new": "In Process"},
        {"field": "assigned_to", "label": "Assigned To", "type": "list", "old": null, "new": ["Maria"]}
      ]
    }
  ],
  "next": null,
  "fields": [
    {"field": "status", "label": "Status"},
    {"field": "assigned_to", "label": "Assigned To"}
  ]
}
```

`type` is `text`, `number`, `date`, `datetime`, `boolean` or `list`. People, tags, linked records,
stages and choices are written by name, as they were called at the time.

`source` says what made the change:

| `source` | Meaning |
| --- | --- |
| `person` | Someone edited the record |
| `bulk` | A bulk edit |
| `import` | A spreadsheet import |
| `api` | A personal access token, a connected app or the org API key |
| `automation` | An [automation rule](../integrations/automation.md), named in `source_name` |
| `system` | BottleCRM itself, such as an invoice becoming overdue; `actor` is `null` |

## What is recorded

- One entry per record for each request, however many fields it changed. What an automation rule
  changes is an entry of its own.
- The fields people work with, and custom fields. Bookkeeping such as counters is left out, and
  secrets such as an invoice's public link are never written down. Long text is kept to its first
  1,000 characters.
- Changes only: creating a record is not an entry, and neither is a save that changes nothing.
- History starts with the release that added it (1.52.0). Earlier changes were not kept.
- Deleting a record deletes its history.

## Who may read it

Whoever may open the record may read its history. Everyone else gets the same `404` as for a record
that does not exist, and so does anyone when the record's module is off. A changed link to a record
of a switched-off module is left out. From 1.83.1, a linked record the reader may not open reads
`A record you cannot open` in place of its name. Changes written by earlier releases did not keep which
record it was, so for those only admins see the names of linked records. A scoped token needs `activities:read` and the record's own
read scope, such as `leads:read`; without either it gets a `403`.

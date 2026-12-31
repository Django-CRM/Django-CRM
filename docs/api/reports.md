# Reports

A report groups the records of one list and counts them, or adds up or averages one of their
amounts. It can be saved, shared with the org, previewed before saving, downloaded as CSV and put on
a [dashboard](#dashboards).
Reports can be made from the six lists that take a [saved view](saved-views.md): leads, contacts,
accounts, deals, tickets and invoices. Routes are in `backend/common/urls.py`, views in
`common/views/report_views.py`, and what a report may ask and how it is worked out in
`common/reports.py`. Dashboards are in `common/views/report_dashboard_views.py` and
`common/report_dashboards.py`.

| Endpoint | Does |
| --- | --- |
| `GET /api/reports/` | The caller's own reports and the org's shared ones |
| `POST /api/reports/` | Save one |
| `GET /api/reports/options/` | What each list can be grouped by and add up |
| `POST /api/reports/preview/` | The figures for a report that is not saved |
| `GET /api/reports/{id}/` | One report |
| `PATCH /api/reports/{id}/` | Change it, its owner only |
| `DELETE /api/reports/{id}/` | Delete it (`204`), its owner or an admin |
| `GET /api/reports/{id}/data/` | Its figures |
| `GET /api/reports/{id}/export/` | Its figures as CSV |
| `GET /api/reports/dashboards/` | The caller's own dashboards and the org's shared ones |
| `POST /api/reports/dashboards/` | Save one |
| `GET /api/reports/dashboards/{id}/` | One dashboard |
| `PATCH /api/reports/dashboards/{id}/` | Change it, its owner only |
| `DELETE /api/reports/dashboards/{id}/` | Delete it (`204`), its owner or an admin |

## Whose records it counts

The records come from the list itself, asked as the person looking. A shared report therefore shows
each viewer their own figures: an admin sees the whole org, and a member sees the records their list
shows them. The report never carries its author's numbers. It also counts what the list holds and
nothing else, so merged tickets are left out, and sample records are counted while they are there.
Converted leads are left out too, unless a leads report's filters hold `"converted": ["true"]`.

## Who may open and change one

A report is private until `is_shared` is true. A private report answers `404` to everyone but its
owner, admins included. A shared one can be opened by every member of the org; only its owner can
change it, and its owner or an admin can delete it, so anyone else is answered `403`.

When a member is removed or their account is deleted, their private reports go with them and the
shared ones stay. A removed member's has an empty `owner_name`; only an admin can delete it.

A report on a list whose [module](modules.md) is off is left out and answers `404`, and comes back
with the module.

## The object

```json
{
  "id": "0d6f6f0e-3f1b-4a57-9d0e-0d6f0a5a7c11",
  "name": "Won this year, by person",
  "module": "opportunities",
  "filters": {"stage": ["CLOSED_WON"], "closed_on__gte": ["2026-01-01"]},
  "group_by": ["person", "closed_month"],
  "measure": "sum",
  "amount_field": "amount",
  "display": "bar",
  "is_shared": true,
  "owner_name": "Asha Rao",
  "is_mine": true,
  "can_delete": true,
  "created_at": "2026-12-30T06:45:00Z",
  "updated_at": "2026-12-30T06:45:00Z"
}
```

- `module` is the list, by the name a saved view uses. It is fixed once the report exists.
- `filters` holds that list's own query parameters and is checked exactly as a saved view's are
  ([What a view may hold](saved-views.md#what-a-view-may-hold)).
- `group_by` is one or two keys from the table below, or empty when `display` is `number`.
- `measure` is `count`, `sum` or `average`. The last two need an `amount_field`; a count takes none.
- `display` is `table`, `bar`, `line`, `pie` or `number`. It is how the apps draw the report, and
  changes nothing in the figures. A `line` needs a month as its first group. A `pie` takes one group
  and no `average`.

A person can keep at most 100 reports.

`GET /api/reports/options/` returns this table for the lists the org has, with labels.
Each group also says whether it is a `month`:

| List | Group by | Amounts |
| --- | --- | --- |
| `leads` | `person`, `status`, `source`, `rating`, `industry`, `tag`, `created_month` | `opportunity_amount` |
| `contacts` | `person`, `account`, `source`, `country`, `tag`, `created_month` | none |
| `accounts` | `person`, `industry`, `country`, `tag`, `created_month` | `annual_revenue` |
| `opportunities` | `person`, `stage`, `pipeline`, `account`, `source`, `type`, `tag`, `created_month`, `closed_month` | `amount` |
| `cases` | `person`, `status`, `priority`, `type`, `account`, `tag`, `created_month`, `closed_month` | none |
| `invoices` | `person`, `status`, `account`, `issued_month`, `due_month`, `paid_month` | `total_amount`, `amount_paid`, `amount_due` |

## The figures

`data/` and `preview/` return the same shape. `preview/` takes the report's fields without a name:

```json
{
  "groups": [{"key": "person", "label": "Assigned to"}],
  "measure": "sum",
  "measure_label": "Total: Amount",
  "rows": [
    {
      "groups": [{"value": "8a4e0c52-...", "label": "Asha Rao"}],
      "currency": "USD",
      "count": 3,
      "value": "4200.00"
    },
    {
      "groups": [{"value": null, "label": "Nobody"}],
      "currency": "USD",
      "count": 1,
      "value": "900.00"
    }
  ],
  "totals": [{"currency": "USD", "count": 4, "value": "5100.00"}],
  "overlapping": true,
  "without_amount": 2,
  "truncated": false
}
```

- **Currencies are never added together.** A sum or average has one row, and one total, per
  currency. A record with no currency counts in the org's default. A count has `currency: null`.
- **`value` is text**, a whole number for a count and two decimals for an amount. The average of no
  records is `null`.
- **`totals` counts each record once.** Under `person` or `tag` a record appears in the row of each
  of its people or tags, so the rows can add up to more; `overlapping` is then `true`.
- **`without_amount`** is how many matching records a sum or average left out because they have no
  amount.
- **Months** are `YYYY-MM` in the org's timezone. Months, stages, statuses and priorities come in
  their own order, and other groups biggest first. Records with no value come last.
- **At most 500 rows** are returned; `truncated` says there were more. A cut keeps the latest months,
  or the biggest groups. `export/` has no such limit.

The CSV has one column per group, then the currency and the figure for a sum or average, then the
number of records. It follows the rules of the [list exports](exports.md#the-response).

## Dashboards

A dashboard is a name and a list of saved reports in order. It holds no figures: ask each report's own
`data/`.

```json
{
  "id": "5b0c7a52-6a0e-4a86-9c39-0d8a4f2f1b77",
  "name": "Monday morning",
  "reports": [{"id": "0d6f6f0e-3f1b-4a57-9d0e-0d6f0a5a7c11", "name": "Won this year, by person"}],
  "is_shared": true,
  "owner_name": "Asha Rao",
  "is_mine": true,
  "can_delete": true,
  "created_at": "2026-12-31T06:45:00Z",
  "updated_at": "2026-12-31T06:45:00Z"
}
```

- `reports` is answered as whole report objects, shortened here. Send it as a list of 1 to 12 report
  ids, all of which the caller can open.
- Who may open, change and delete a dashboard follows the rules for a report, and so does what happens
  when its owner leaves.
- **A shared dashboard takes shared reports only.** Anything else is refused with `400`, naming the
  reports that are private.
- A report the caller cannot open is left out of `reports`: one made private or deleted since, or one
  on a list whose module is off. When the owner saves, those they were not shown are kept, at the end.

`GET /api/reports/dashboards/` answers `{"dashboards": [...], "limit": 50, "report_limit": 12}`: how
many a person can keep, and how many reports one holds.

## Tokens

The resource is `reports`. `reports:read` lists reports and dashboards, opens them and
previews a report; `reports:write` saves, changes and deletes. The figures belong to the list they count, so `data/`,
`export/` and `preview/` also need that list's own scope, `opportunities:read` for a report on deals
for example. The organization API key reaches shared reports and dashboards only.

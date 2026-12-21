# Tickets

A ticket is a support request from a customer: a subject, a description,
an account and contacts, an assignee, a priority, a status, and a thread
of replies. Agents answer from the ticket page, watchers follow along
without replying, and customers see their own tickets in the portal. An
admin can switch the Tickets module off in
[Modules](../getting-started/modules.md), which takes tickets, approvals,
routing, escalation, CSAT and portal tickets down with it.

The code is `Case` in `backend/cases/models.py` (tickets are cases
internally), the views in `backend/cases/views.py`, and the pages under
`frontend/src/routes/(app)/tickets/` (including `approvals/`, `board/` and
`analytics/`). The API reference is [Cases](../api/cases.md).

## The record

| Field | Notes |
| --- | --- |
| `name`, `description` | The subject (at most 64 characters) and the body. |
| `status` | `New`, `Assigned`, `Pending`, `Closed`, `Rejected` or `Duplicate`. The open queue is `New`, `Assigned` and `Pending`. |
| `priority` | `Low`, `Normal`, `High` or `Urgent`. |
| `case_type` | `Question`, `Incident` or `Problem`. |
| `account`, `contacts` | The account the ticket belongs to and the contacts it is about. |
| `assigned_to`, `teams`, `tags`, `watchers` | Who works it, which teams own it, how it is filed, and who follows it without replying. |
| `closed_on` | When it was closed. |
| `sla_first_response_hours`, `sla_resolution_hours` | The targets for this ticket, filled in from the org's escalation policy (or the workflow defaults) when the ticket is saved. |
| `first_response_at`, `resolved_at` | When the first reply and the resolution happened. |

## How it moves

A ticket is created `New` and moves to `Assigned` when somebody takes it.
Replying and changing the status are one action on the ticket page: the
status select beside the reply sets the status when the reply is sent,
and an empty choice leaves the status alone. `Closed`, `Rejected` and
`Duplicate` end the ticket's life in the queue.

Closing can be gated. An admin-configured approval rule with the
`pre_close` trigger (`ApprovalRule` in `backend/cases/approvals.py`)
requires approval before a matching ticket (by priority, type or team)
can close; the request appears under `tickets/approvals/` for the
approvers, with a reason required to reject.

SLA targets come from the org's escalation policy. A periodic scanner,
`escalate_sla_breaches` in `backend/cases/tasks.py`, fires escalation
actions (notifications) on tickets past their first-response or
resolution deadline, at most 3 times per ticket and no more than once an
hour. A deadline that passed while Tickets was off never escalates.

Saved replies (macros) are reusable canned responses, either shared with
the whole org or personal to one person. Applying one fills the composer
and can also set a status, a priority, assignees and tags, through the
same update path as a ticket edit (`backend/macros/models.py`).

Inbound email can open tickets, and a CSAT survey link can be sent when
one closes; both stop while Tickets is off.

## Who sees what

Read and write are different rules (`visible_cases_qs` and
`writable_cases_qs` in `backend/cases/access.py`):

- **Open** a ticket: org admins see every ticket in the org. Anyone else
  sees tickets they created, are assigned to, or watch.
- **Reply or change** it: the creator or an assignee (or an admin). A
  watcher can open the ticket but not reply, and gets `403`.
- A ticket the caller may not open answers `404`, the same as an id that
  does not exist, so opening a ticket never confirms another person's
  ticket exists.
- **Customers** see only their own tickets in the portal, contact by
  contact: a colleague at the same account cannot read a ticket they
  were not put on.

## The API

All routes are under `/api/cases/`.

| Route | What it does |
| --- | --- |
| `GET` / `POST /api/cases/` | List or create tickets. |
| `GET` / `PUT` / `DELETE /api/cases/<id>/` | One ticket. |
| `POST /api/cases/<id>/comment/` | Reply on a ticket. |
| `GET /api/cases/<id>/time-entries/` | Time logged on the ticket (see [Timesheet](timesheet.md)). |
| `GET /api/cases/<id>/solution-suggestions/` | Published knowledge base articles for the ticket (see [Knowledge base](knowledge-base.md)). |
| `GET /api/cases/<id>/approvals/` | Approval requests on the ticket. |
| `GET /api/cases/kanban/` | The board view. |
| `GET /api/cases/export/` | Export the list. |

## Modules

| Route | Needs |
| --- | --- |
| `/api/cases/...` (including approvals, routing, escalation, analytics, CSAT and saved replies) | Tickets |
| `/api/cases/<id>/time-entries/...` | Tickets and Timesheet |
| `/api/cases/<id>/solution-suggestions/` | Tickets and Knowledge base |
| `/api/portal/cases/` | Tickets |

While Tickets is switched off its routes answer as every off module does
([Modules (API)](../api/modules.md#what-an-off-module-answers)), SLA
escalation stops, CSAT survey links stop opening, and customers stop
seeing their tickets in the portal.

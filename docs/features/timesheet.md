# Timesheet

Time is logged against a ticket or a project, as a running timer or as a
manual entry. The timesheet shows one person's week, day by day; the time
report totals stopped entries by agent, ticket, project or account. An admin
can switch the Timesheet module off in
[Modules](../getting-started/modules.md), which takes time entries off
tickets and projects too.

The code is `TimeEntry` in `backend/cases/models.py`, the views in
`backend/cases/time_views.py` (with `create_entry` and `start_timer` shared
with projects through `backend/projects/views.py`), and the pages under
`frontend/src/routes/(app)/timesheet/`.

## The record

| Field | Notes |
| --- | --- |
| `started_at`, `ended_at` | `ended_at` is `null` while the timer is running. The end cannot be before the start. |
| `duration_minutes` | Recomputed on save from the two timestamps; `0` while running. |
| `case` / `project` | Exactly one of the two is set on every write; the database refuses both. Deleting a project keeps its entries with `project` cleared, so an entry can end up with neither. |
| `task` | Optional: a task on the project, when logging project time. |
| `profile` | Who logged it. A profile can have at most one running timer. |
| `description` | Free text, blank by default. |
| `billable` | Whether the entry can be billed. On a project, a non-billable project forces this off (`billable_on` in `backend/projects/entries.py`). |
| `hourly_rate`, `currency` | The rate in force when the entry was logged, kept as a snapshot so later rate changes do not rewrite history. Project time fills the rate from the person's project rate, else the project's (`rate_for` in `backend/projects/entries.py`). |
| `invoice` | Set when the entry has been pushed to a draft invoice. |
| `auto_stopped` | Set by the auto-stop task when a forgotten timer is killed. |

## How it moves

Start a timer from a ticket or a project (`POST .../time-entries/start/`);
starting a second one answers `409`. Log time manually instead with
`POST .../time-entries/`. Stop the timer with
`POST /api/time-entries/<id>/stop/`; stopping is the owner's (or an admin's)
own action and is not gated on the ticket still being writable. Editing and
deleting an entry are also owner or admin only.

A Celery beat task, `auto_stop_stale_timers` in `backend/cases/tasks.py`,
stops timers older than 12 hours and marks them `auto_stopped`. It skips
orgs with Timesheet off and leaves running a timer that went stale while
the module was off.

The timesheet (`GET /api/time-entries/timesheet/`) defaults to the caller's
own week, Monday to Sunday, grouped by day with running timers included and
a live duration. An admin may pass another person's `profile`. The report
(`GET /api/time-entries/report/`, and `/report/export/` for CSV) covers
stopped entries only, defaulting to the last 30 days, and the export is the
same window as the on-screen report.

## Who sees what

- **On a ticket**: listing, logging and starting need read access to the
  ticket; logging and starting also need the ticket's write rule, so a
  watcher who can only read gets `403`. A ticket the caller may not open
  answers `404`.
- **On the timesheet and report**: non-admins see only their own entries
  (`_visible_entry_qs` in `backend/cases/time_views.py`); admins see the
  org's. A non-admin asking for another person's timesheet gets `403`.
- **Editing, deleting and stopping**: the entry's owner or an org admin.

## The API

Ticket-scoped routes are under `/api/cases/<id>/`, project-scoped ones
under `/api/projects/<id>/` (both through `projects/views.py`); the
entry-scoped ones are under `/api/time-entries/`.

| Route | What it does |
| --- | --- |
| `GET /api/cases/<id>/time-entries/` | List the ticket's entries. |
| `POST /api/cases/<id>/time-entries/` | Log a manual entry. |
| `POST /api/cases/<id>/time-entries/start/` | Start a timer; `409` if one is already running. |
| `GET /api/cases/<id>/time-summary/` | Totals and the per-profile breakdown. |
| `POST /api/time-entries/<id>/stop/` | Stop a running timer. |
| `PUT` / `DELETE /api/time-entries/<id>/` | Edit or delete an entry (owner or admin). |
| `GET /api/time-entries/timesheet/` | A person's week, grouped by day. |
| `GET /api/time-entries/report/` | Totals by agent, ticket, project or account. |
| `GET /api/time-entries/report/export/` | The report as `text/csv`. |

## Modules

| Route | Needs |
| --- | --- |
| `/api/time-entries/...` | Timesheet, and Tickets or Projects |
| `/api/cases/<id>/time-entries/...`, `/api/cases/<id>/time-summary/` | Tickets and Timesheet |
| `/api/projects/<id>/time-entries/...` | Projects and Timesheet |

While Timesheet is switched off its routes answer as every off module
does ([Modules (API)](../api/modules.md#what-an-off-module-answers)), and
running timers are no longer stopped automatically.

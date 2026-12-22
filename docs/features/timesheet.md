# Timesheet

A time entry is a stretch of work one person did on a ticket or a project. You log it by
starting a timer, or by typing the minutes afterwards. Each entry keeps the rate it was logged
at, so a rate change later never rewrites what past work was worth. The timesheet shows one
person's week, the report shows where everyone's time went, and an admin turns billable time
into a draft invoice.

Timesheet is a module, **Timesheet**, on for every org by default; an admin can switch it off in
[Modules](../getting-started/modules.md). It needs no other module to be switched on, but time is
logged on tickets and projects, so it is usable while either is on. The model is `TimeEntry` in
`backend/cases/models.py`, the routes are in `backend/cases/time_views.py`, and the project rules (rate and billable defaults) are in
`backend/projects/entries.py`. The web pages are `frontend/src/routes/(app)/timesheet/`.

## The entry

| Field | Notes |
| --- | --- |
| `case` | The ticket it was logged on, or `null` |
| `project` | The project it was logged on, or `null`. An entry has at most one of `case` and `project`; the database refuses both (`time_entry_one_parent`) |
| `task` | Optional, and only on project time: a task on that project |
| `profile` | Who logged it. Always the caller; it cannot be sent or changed |
| `started_at`, `ended_at` | `ended_at` is `null` while the timer runs, and never before `started_at` |
| `duration_minutes` | Worked out from the two times on every save, in whole minutes; 0 while running |
| `description` | What was done. Required when logging time by hand |
| `billable` | Whether the time can go on an invoice. See [Rates and billable time](#rates-and-billable-time) |
| `hourly_rate` | The rate saved on the entry when it was logged, 0 or more, or `null` |
| `currency` | The entry's currency |
| `invoice` | The invoice it was billed on, or `null` |
| `auto_stopped` | `true` when the timer was stopped for its owner; see [Forgotten timers](#forgotten-timers) |

A read also carries `project_name` and `invoiced` (whether `invoice` is set). While Invoices is
switched off, `invoice` reads `null` but `invoiced` still says the entry is billed.

## Logging time

On a ticket, the **Time** panel shows the ticket's total and billable time, and offers:

- **Start timer**: starts the clock now. **Stop** ends it, showing how long it has run.
- **Log time**: minutes (1 to 1440), what was done, an optional rate per hour and a
  **Billable** box. The entry is saved as the last that many minutes, ending now. The currency is
  the org's, not something the form sends.

On a project, time is logged the same way; see
[Time on a project](projects.md#time-on-a-project).

**One running timer per person.** A second start, on any ticket or project, answers `409` with
`running_entry_id`, `running_case_id` and `running_project_id`, so the app can point at the timer
that is already running. The database backs this up with the `one_active_timer_per_profile`
constraint.

Logging time and starting a timer are work on the ticket or project, so they need write access
to it, not just read access: on a ticket that is the rule for replying (a watcher can read the
ticket but gets `403`). Stopping a timer is not checked against the ticket: it is the owner's (or
an admin's), so someone taken off a ticket can still stop their own clock.

### Editing and deleting

The owner of an entry, or an admin, may edit or delete it; anyone else gets `403`. On a ticket,
the web page can switch an entry between billable and not, and delete it. The web and phone apps
have no form for changing an entry's times: that edit goes through the API,
`PUT /api/time-entries/<id>/`. An edit can
change the times, the description, `billable`, `hourly_rate` and `currency`, and on project time,
the `task`. On project time the currency stays the project's, a member's new rate is ignored, and
an entry on a `non_billable` project stays not billable (`TimeEntryDetailView.put`). An edit
cannot move an entry to another ticket, project or person. A description cannot be
cleared. An entry already on an invoice cannot be edited or deleted: `400` "Cannot edit an entry
that has been invoiced." (or "delete"). Cancelling the invoice frees it again, unless a payment
was recorded on it; see [Cancelling frees the time](projects.md#cancelling-frees-the-time).

## Rates and billable time

On a ticket, an entry takes what was sent: the rate typed, if any, and billable only if
`billable` is `true`. The default is not billable.

On a project the rules are the project's (`rate_for` and `billable_on` in
`backend/projects/entries.py`):

- The rate is the person's rate on the project, else the project's `hourly_rate`, else none.
  Only an admin may type a rate; a member's typed rate is ignored.
- Time is billable unless `billable` is sent as `false`, and never billable on a
  `non_billable` project.
- The currency is always the project's.

A timer start reads `billable` as `true` or `false` (a JSON boolean or those two strings);
anything else is `400` `{"billable": ["Send true or false."]}`.

Billable value is minutes over 60 times the entry's own `hourly_rate`. An entry with no rate is
counted as billable time but adds nothing to the value.

## Who sees what

- **A member** sees only their own entries: in a ticket's or project's list, on the timesheet,
  in the report and in the export.
- **An admin** sees everyone's in the org, and through the API may open another person's
  timesheet or report with `?profile=<id>`; the web timesheet always shows your own week.
- A member who asks for someone else's gets `403` rather than an empty answer, which would read
  as "logged nothing": "Only admins can view another profile's timesheet." on the timesheet, and
  "Only admins can report on another profile's time." on the report and export.
- A ticket's time summary (`GET /api/cases/<id>/time-summary/`) is for anyone who may open the
  ticket. It gives the ticket's total and billable minutes and each person's minutes.
- Only admins bill time; see [Bill the time](projects.md#bill-the-time).

## The timesheet

**Timesheet** (`/timesheet`) is your own week, Monday to Sunday, one column per day, with the days
that have nothing logged shown as **Nothing logged**. Today's column is the org's today, in the
org's timezone. **Previous week**, **This week** and **Next week** move the window.

Above the week are four figures:

| Figure | Meaning |
| --- | --- |
| Logged this week | Every entry in the week, running timers included |
| Billable | The billable part, and its share of logged time |
| Billable value | At the rate saved on each entry |
| Not yet invoiced | How many billable entries have no invoice |

Each entry shows its time, the ticket or project it was logged on (linked), its description, and
one of: **running**, **internal** (not billable), or **billed** with a link to the invoice. An
entry whose project was deleted shows no link. While a timer runs, a banner at the top shows it
with a **Stop timer** button; its minutes keep counting on the page.

The API behind it is `GET /api/time-entries/timesheet/`, with optional `start` and `end`
(`YYYY-MM-DD`, both or neither, the end on or after the start) and `profile` (admins only). With
no window it answers the current week. It answers `days`, each with its `entries`,
`total_minutes` and `billable_minutes`, the week's `total_minutes` and `billable_minutes`,
`running_count` and `server_now`. A running entry carries `is_running: true` and
`live_duration_minutes`.

## On the phone

The phone app has the same week under **Timesheet**, in your profile under "Where your work shows
up", with **Previous week**, **Next week**, a **Stop timer** button for a running timer, and a
**Time report** (`mobile/lib/screens/timesheet/`). The row is hidden while Timesheet is off.

## The report

**Report** (`/timesheet/report`) shows where the time went over a window, the last 30 days by
default. Pick **From** and **To**, **Group by** (Agent, Ticket, Project or Account) and **Show**
(all time, billable only or non-billable only). The filters are in the address, so a report can be
bookmarked or sent as a link. Grouping by project, and the `project` filter, are offered only
while Projects is on.

Each row has the minutes logged, the billable minutes, the billable value and the number of
entries, largest first; rows by agent also show the billable share. Time with no ticket, project
or account is one row named "No ticket", "No project" or "No account". Only stopped entries
count: a running timer is counted once it is stopped.

**Export CSV** downloads the same window as one row per entry, with the columns Date, Agent,
Ticket, Project, Account, Description, Minutes, Hours, Billable, Rate, Currency, Value and
Invoice. The Invoice column is blank while Invoices is off.

The routes are `GET /api/time-entries/report/` and `GET /api/time-entries/report/export/`; see
[Reports](projects.md#reports) for the parameters (`csv_rows` and `build_report` in
`backend/cases/time_reports.py`).

## Forgotten timers

A scheduled job (`auto_stop_stale_timers` in `backend/cases/tasks.py`) runs every 30 minutes and
stops any timer that has been running for more than 12 hours. The entry ends at the moment it is
stopped and is marked `auto_stopped`, and its owner can set the end time to when the work really
ended through the API (`PUT /api/time-entries/<id>/`). On project
time, the budget check runs afterwards. Nothing runs without a Celery beat process
([Email and Celery](../self-hosting/email-and-celery.md#running-a-worker)).

## Deleting around time

- Deleting a ticket deletes its time entries. While Timesheet is off, deleting a ticket that has
  time on it is refused with `409` instead, since the time is out of sight; see
  [Deleting around an off module](../api/modules.md#deleting-around-an-off-module).
- Deleting a project keeps its time entries, with the project cleared; see
  [Closing a project](projects.md#closing-a-project).

## When Timesheet is off

Time entries leave every menu, ticket and project, on the web and the phone. The `/timesheet`
pages answer `404` "Timesheet is switched off for this organization." (`moduleGuard` in
`frontend/src/lib/server/v2/modules.ts`).
Every time route answers as any off module does
([Modules (API)](../api/modules.md#what-an-off-module-answers)). Nothing is deleted: the entries
are back when the module is switched on.

Forgotten timers are not stopped while it is off. A timer that went stale during that time stays
running when the module comes back, so its owner can stop it with the right end time.

Time on tickets also stops while Tickets is off, and time on projects while Projects is off:

| Route | Needs |
| --- | --- |
| `/api/cases/<id>/time-entries/...`, `/api/cases/<id>/time-summary/` | Tickets and Timesheet |
| `/api/projects/<id>/time-entries/...` | Projects and Timesheet |
| `/api/time-entries/...` | Timesheet, and Tickets or Projects |
| `/api/invoices/from-time-entries/` | Invoices, Timesheet, and Tickets or Projects |

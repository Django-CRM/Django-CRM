# Tickets

A ticket (stored as `Case` in `backend/cases/models.py`, and called a ticket across the web and
phone apps) tracks a customer support request from arrival to resolution. Replies, internal notes,
attachments, inbound emails, watchers, linked knowledge-base articles, approvals, logged time, and
a customer satisfaction survey hang off it; business-hours SLA clocks count down to first response
and resolution; scheduled escalations chase overdue tickets; and customers can follow and answer
their own tickets by email or in the customer portal.

Tickets are a module, **Tickets** (`tickets`, in the Serve group), on for every org by default; an
admin can switch it off in [Modules](../getting-started/modules.md). The backend code lives in
`backend/cases/`, with saved replies in `backend/macros/` and business calendars in
`backend/business_hours/`. The web pages live under `frontend/src/routes/(app)/tickets/`. For exact
request and response shapes, see [Cases (API)](../api/cases.md), [Macros (API)](../api/macros.md),
and [Customer portal (API)](../api/customer-portal.md).

## What a ticket holds

There is no sequential ticket number. The subject (`name`) identifies the ticket in the app; the
first 8 hex characters of the UUID appear only as a `[Case #xxxxxxxx]` tag in outbound email
subjects (`short_case_id` in `backend/cases/inbound/threading.py`).

| Field | Notes |
| --- | --- |
| `name` | Required, max 64 characters. Unique case-insensitively among tickets the caller may open (`CaseCreateSerializer.validate_name` in `backend/cases/serializer.py`, scoped through `visible_cases_qs` so hidden tickets cannot be probed) |
| `status` | Required on create and `PUT`. Open: `New`, `Assigned`, `Pending`. Terminal (`TERMINAL_STATUSES` in `backend/cases/workflow.py`): `Closed`, `Rejected`, `Duplicate`. `Duplicate` can only be set by merging (`duplicate_refusal`) |
| `priority` | Required on create and `PUT`: `Low`, `Normal`, `High`, `Urgent`. Determines the ticket's SLA targets |
| `case_type` | Optional: `Question`, `Incident`, `Problem`, or unset (`null`) |
| `description` | Optional text |
| `account` | Optional on create, **write-once** afterwards (`CaseCreateSerializer.__init__` marks it read-only when updating, so edits silently ignore it). Must belong to the org and be readable by the caller (`validate_account`) |
| `contacts`, `assigned_to`, `teams`, `tags` | Org-scoped many-to-many links. Assignees and tags must be active in the org (`is_active=True`). On `PATCH`, omitted keys stay untouched; on `PUT`, teams, assignees, and tags are cleared and replaced unconditionally, and contacts replace the ones the caller may open via `replace_visible_contacts` (`CaseDetailView.put` in `backend/cases/views.py`) |
| `closed_on` | Optional date; managed automatically when moving into or out of `Closed` (see [Closing, reopening, and CSAT](#closing-reopening-and-csat)) |
| `stage`, `kanban_order` | Pipeline column (`CaseStage`) and column ordering on custom ticket boards |
| `parent`, `is_problem` | Optional parent ticket (up to 3 levels deep) and umbrella problem flag |
| `custom_fields` | Org-defined fields targeting `Case` |

Read-only tracking fields returned on reads include `first_response_at`, `resolved_at`,
`sla_first_response_hours`, `sla_resolution_hours`, `sla_paused_at`,
`first_response_sla_deadline`, `resolution_sla_deadline`, `is_sla_first_response_breached`,
`is_sla_resolution_breached`, `is_sla_first_response_at_risk`, `is_sla_resolution_at_risk`,
`escalation_count`, `last_escalation_fired_at`, `parent_summary`, `child_count`, and
`time_summary`.

The web edit form (`frontend/src/routes/(app)/tickets/[id]/edit/+page.server.ts`) uses a single
select for `assigned_to` and sends it only when changed, so editing another field does not drop
co-assignees. It omits `account` (write-once), `teams`, and `tags`, relying on `PATCH` to leave
them intact.

### Attached to a ticket

- **Comments and internal notes**: public comments (`is_internal=False`) and internal notes
  (`is_internal=True`), each up to 10,000 characters (`COMMENT_MAX_LENGTH` in
  `backend/common/models.py`). Public replies go to customers and can satisfy the first-response
  SLA; internal notes stay visible only to staff who can open the ticket.
- **Attachments**: files up to 25 MB (`ATTACHMENT_MAX_BYTES` in `backend/common/utils.py`),
  uploaded on create, `PUT`, or reply (`POST /api/cases/<id>/`), or saved from inbound email
  (`_store_attachments` in `backend/cases/inbound/pipeline.py`, which skips oversized files rather
  than failing the email).
- **Email thread**: `EmailMessage` records for inbound and outbound mail. The detail response
  (`CaseDetailView.get` in `backend/cases/views.py`) includes up to the 50 most recent non-dropped
  inbound emails in the conversation view.
- **Watchers, articles, approvals, time, activity, and CSAT**: watchers (`CaseWatcher`), linked
  knowledge-base articles (`Solution`, empty while Knowledge base is off), approval requests
  (`Approval`), time entries (`TimeEntry`, `time_summary` is `null` while Timesheet is off), an
  audit activity stream (last 20 on detail, paginated at `GET /api/cases/<id>/activities/`), and at
  most one CSAT survey (`CsatSurvey`).

## How a ticket arrives

Tickets can be raised five ways:

1. **Web, mobile, or API**: `/tickets/new` defaults to status `New` and priority `Normal`
   (`getTicketFormOptions` in `frontend/src/lib/server/v2/tickets.ts`). Creating a ticket through
   `CaseListView.post` (`backend/cases/views.py`) emails its assignees via
   `send_email_to_assigned_user` (`backend/cases/tasks.py`).
2. **CSV import**: preview (`POST /api/cases/import/preview/`) validates every row before commit
   (`POST /api/cases/import/commit/`) writes them in a single transaction, writing nothing if any
   row fails (`backend/cases/import_views.py`, `backend/cases/services/csv_import.py`). Uploads are
   capped at 5 MB and 5,000 data rows.
3. **Inbound email**: mail arriving at an active `InboundMailbox` with `creates="tickets"` (via AWS
   SES/SNS, Postmark, or Mailgun) runs through `ingest` in `backend/cases/inbound/pipeline.py`.
   Threading (`find_existing_case` in `backend/cases/inbound/threading.py`) matches `In-Reply-To`
   and `References` against `EmailMessage.message_id`, `Case.external_thread_id`, and
   `Case.alt_thread_ids` (inherited from merged duplicates), then falls back to `[Case #xxxxxxxx]`
   in the subject line only if the sender is already a contact on that ticket
   (`_sender_is_on_case`). Unmatched mail opens a `New` ticket using the mailbox's
   `default_priority`, `default_case_type`, and active `default_assignee` (a deactivated default
   assignee is ignored). See [Inbound email](../integrations/inbound-email.md).
4. **Web forms**: a published web form targeting tickets opens a ticket and attaches the submitter
   as a contact. Until an agent posts the first public reply (`first_response_at` set), status
   update emails and CSAT surveys are suppressed (`_unanswered_web_form_ticket` in
   `backend/cases/tasks.py`) so strangers cannot use a public form to trigger unsolicited email. See
   [Web forms](../integrations/web-forms.md).
5. **Customer portal**: signed-in contacts create `New` tickets with `name`, `description`, and
   `priority` (`PortalCaseListView.post` in `backend/cases/portal_views.py`); `created_by` stays
   `null`.

### Auto-routing

When a ticket is created, active `RoutingRule` rows for the org run synchronously inside the
creation transaction, ordered by `priority_order` ascending and then `created_at` (`evaluate` in
`backend/cases/routing.py`). Creators that attach contacts, tags, or assignees after the initial
`Case.save()` (the API create view, customer portal, web forms, and CSV import) wrap the block in
`route_after_relations()` (`backend/cases/signals.py`) so routing sees those relations; inbound
email attaches `_routing_mailbox_id` and `_routing_from_domain` before saving.

Each rule evaluates its `conditions` list with AND semantics across `priority`, `case_type`,
`account`, `tags`, `from_email_domain`, `mailbox_id`, and `custom_fields.<key>`, using `eq`, `in`,
`contains`, or RE2-backed `regex` (`compile_pattern`, max 500 characters, linear-time with no
backreferences or lookarounds). Supported strategies:

- `direct`: assigns the first active profile in `target_assignees` (ordered by ID).
- `round_robin`: cycles through active `target_assignees` using a row-locked cursor in
  `RoutingRuleState` (`_round_robin`).
- `least_busy`: picks the active profile in `target_assignees` with the fewest active non-terminal
  tickets (`_least_busy`).
- `by_team`: adds `target_team` to `case.teams`.

By default `stop_processing` is `true`, so evaluation stops at the first match. Every matched rule
writes a `ROUTED` activity row even when its target pool is empty. Admins can dry-run routing
against an existing ticket without mutating state via `POST /api/cases/routing-rules/<id>/test/`
(`RoutingRuleTestView` in `backend/cases/routing_views.py`).

## How a ticket moves

### Queue, board, and bulk actions

- **Queue (`/tickets`)**: defaults to open tickets (`New`, `Assigned`, `Pending`), 25 per page
  (`ticketListQuery` in `frontend/src/lib/server/v2/list-queries.ts` and `listTickets` in
  `frontend/src/lib/server/v2/tickets.ts`). Passing `?all=1` (clicking **include closed**) includes
  closed and rejected tickets. Soft-deleted tickets (`is_active=False`) and merged duplicates
  (`merged_into` set or `status="Duplicate"`) stay hidden by default (`case_list_queryset` in
  `backend/cases/views.py`); admins can pass `?include_deleted=true` to the API and anyone can pass
  `?show_merged=true`. Export (`GET /api/cases/export/`, `CaseExportView` in
  `backend/cases/export_views.py`) streams CSV over the exact same filtered queryset.
- **Board (`/tickets/board`)**: runs in **status mode** by default (`CaseKanbanView` in
  `backend/cases/kanban_views.py`; the web board omits the `Duplicate` column) or **pipeline mode**
  when an active `CasePipeline` is picked. Each column returns up to 100 cards. Dragging a card or
  using **Move to** calls `PATCH /api/cases/<id>/move/` (`CaseMoveView.patch`), which enforces
  write access, keeps a ticket inside its current pipeline once placed in one, locks the target
  `CaseStage` row to enforce `wip_limit` (never blocking reorders inside the same stage), updates
  `Case.status` when the stage sets `maps_to_status`, and runs the same merge-lock, `Duplicate`,
  and close-approval checks as `PATCH`.
- **Bulk actions**: `POST /api/cases/bulk/update/` and `POST /api/cases/bulk/delete/`
  (`backend/cases/bulk_views.py`) accept up to 200 ticket IDs per call (`MAX_BULK_IDS = 200`).
  Bulk updates suppress automation rules (`suppress_rules()`) and write each ticket through
  `cases.updates.update_case` in its own savepoint (with tags appended rather than replaced, and
  assignees replaced), reporting per-ticket outcomes (`updated`, `no_access`, `merged`,
  `approval_required`, `invalid`).
- **Hard delete vs. soft delete**: deleting a single ticket via `DELETE /api/cases/<id>/`
  (`CaseDetailView.delete` in `backend/cases/views.py`) **hard-deletes** the row (unless blocked
  by a module-off guard). Deleting via `POST /api/cases/bulk/delete/` (`BulkDeleteCasesView.post`
  in `backend/cases/bulk_views.py`) **soft-deletes** (`is_active=False`) and writes `DELETE`
  activity rows directly.

### Replies, mentions, watchers, and saved replies

- **Posting replies**: `POST /api/cases/<id>/` (`CaseDetailView.post` in `backend/cases/views.py`)
  accepts a comment, an attachment, or both, with `is_internal` marking an internal note. In the
  web composer (`actions.reply` in `frontend/src/routes/(app)/tickets/[id]/+page.server.ts`), an
  agent can also pick a status change (`Assigned` or `Pending`) on send. The reply posts first;
  status updates and macro actions run afterwards so a refused status change never discards the
  reply.
- **First response**: the first public comment authored by a staff profile (`commented_by` set,
  `is_internal=False`) stamps `first_response_at` (`_maybe_stamp_first_response` in
  `backend/cases/signals.py`). Internal notes and customer comments never stamp it.
- **Mentions and watchers**: `@username` in a comment or internal note matches the lowercase email
  local-part of an active profile in the org (`parse_mentions` and `resolve_mentions` in
  `backend/cases/notifications.py`). Each resolved mention (excluding self-mentions and app
  members) adds the person as a watcher (`subscribed_via="mention"`) and creates a `case.mentioned`
  in-app notification, throttled to one per recipient and ticket every 60 seconds
  (`MENTION_RATE_LIMIT_SECONDS`). Other active watchers receive `case.commented`, excluding the
  author and anyone just mentioned. Anyone who can open a ticket (except app members, `403`) can
  watch or unwatch it manually (`WatchView` in `backend/cases/watcher_views.py`).
- **Saved replies (macros)**: `backend/macros/views.py` and `backend/macros/render.py`. `org`
  macros are usable by everyone and managed by admins; `personal` macros are private to their
  owner. `POST /api/macros/<id>/render/` expands the seven supported placeholders
  (`%customer_name%`, `%customer_email%`, `%case_id%`, `%case_subject%`, `%agent_name%`,
  `%agent_email%`, `%org_name%`), leaves unknown tokens literal, and increments `usage_count`. A
  macro may also carry actions (`set_status` except `Duplicate`, `set_priority`, `set_assignees`,
  `add_tags`) applied via `POST /api/macros/<id>/apply/` through `cases.updates.update_case` (the
  same gates as `PATCH`: assignees replace, tags append, and an action whose assignees are all
  deactivated or tags all archived is skipped rather than clearing existing assignees). In the web
  composer, picking a macro with text inserts it at the caret and shows removable **Also on send**
  chips; a macro with no text shows **Apply** and runs its actions at once. See
  [Macros (API)](../api/macros.md).
- **Knowledge-base articles**: when Knowledge base is on, agents can link or unlink articles on a
  ticket (`CaseSolutionLinkView`, `CaseSolutionUnlinkView` in `backend/cases/views.py`) and search
  published suggestions seeded from the ticket's subject and description (`SolutionSuggestionsView`
  in `backend/cases/kb_views.py`, default 5 results, max 20). Agent suggestions show any article
  with `is_published=True`; customers in the portal only see articles that are both `is_published`
  and `status="approved"` (`published_articles` in `backend/cases/portal_views.py`).

### Closing, reopening, and CSAT

Every path that moves a ticket into `Closed` (`POST`, `PUT`, `PATCH`, board move, bulk update,
macro apply, and `close-with-children`) applies two server rules:

1. **Close dating and `resolved_at`**: `closing_date` (`backend/cases/approvals.py`) supplies today
   in the org's timezone when a close sends no `closed_on` (or `null`), honours an explicit date
   the caller sends, and keeps the stored date when editing a ticket that is already `Closed`.
   `case_pre_save_stamp_resolved_at` (`backend/cases/signals.py`) stamps `resolved_at` on entry
   into `Closed`, fills missing `closed_on` dates for non-API writers (such as CSV import), and
   clears both `resolved_at` and `closed_on` when a ticket leaves `Closed` (open statuses never
   retain a `closed_on` date).
2. **Pre-close approval gate**: `close_refusal` (`backend/cases/approvals.py`) blocks the move into
   `Closed` with `400` if an active `pre_close` `ApprovalRule` matches the incoming priority,
   case type, and teams and no `approved` `Approval` exists for that ticket and rule. (Create via
   `POST` skips this check because an approval requires an existing ticket.)

**Auto-reopen**: when a customer replies to a `Closed`, non-merged ticket that has a `closed_on`
date, either through the portal (`_evaluate_reopen` in `backend/cases/signals.py`, triggered on
public comments with `commented_by=None`) or via threaded inbound email
(`maybe_reopen_for_inbound_email`), BottleCRM checks the org's `ReopenPolicy` (defaults in
`REOPEN_DEFAULTS`: enabled, `reopen_window_days=7` [configurable 1 to 365],
`reopen_to_status="Pending"` [must be `New`, `Assigned`, or `Pending`], `notify_assigned=True`).
If the reply arrives within `reopen_window_days` calendar days of `closed_on` in the org's
timezone, the ticket moves to `reopen_to_status`, `closed_on` and `resolved_at` clear, a
`REOPENED` activity is recorded, and assignees are emailed if `notify_assigned` is on. A reply
after the window leaves the ticket closed and marks the `COMMENT` activity with
`out_of_reopen_window=True`.

**CSAT surveys**: moving a ticket into `Closed` when `Org.csat_enabled` is true queues
`send_csat_survey` (`backend/cases/tasks.py`) via `_maybe_schedule_csat` (`backend/cases/signals.py`)
with a 30-minute delay (`CSAT_SEND_DELAY_MINUTES = 30`). When the task executes, it skips if the
ticket was reopened, Tickets is off, `csat_enabled` is off, a survey already exists for the ticket
(`OneToOneField`), the ticket is an unanswered web-form ticket, or no contact has an email.
Otherwise it emails one link (`/csat/<token>`, valid for 30 days, `CSAT_TOKEN_TTL_DAYS = 30`) to
the earliest-created contact with an email (`_select_primary_contact`). Customers submit a 1 to 5
rating and optional comment at `/api/public/csat/<token>/` (`PublicCsatView` in
`backend/cases/csat_views.py`) and may revise their answer for 24 hours after first submitting
(`EDIT_WINDOW_HOURS = 24`); edits after that return `409`.

## SLAs, business hours, and escalations

### Targets

When a ticket is inserted, `case_pre_save_sla_targets` (`backend/cases/signals.py`) fills
`sla_first_response_hours` and `sla_resolution_hours` from the org's active `EscalationPolicy` for
that priority, falling back independently to the built-in defaults in `backend/cases/workflow.py`
(`resolve_sla_targets`):

| Priority | Default first response | Default resolution | Default next response |
| --- | --- | --- | --- |
| `Urgent` | 1 hour | 4 hours | 1 hour |
| `High` | 4 hours | 24 hours | 4 hours |
| `Normal` | 8 hours | 48 hours | 8 hours |
| `Low` | 24 hours | 72 hours | 24 hours |

Policy targets accept 1 to 8,760 hours (`MAX_SLA_HOURS`). Changing a ticket's priority re-derives
both stored targets immediately, which can place an older ticket past its new deadline.

`next_response_hours` is not stored on the ticket: analytics read it at query time from active
`EscalationPolicy` rows (`resolve_next_response_targets` in `backend/cases/workflow.py`) to score
follow-up customer waits after the first agent reply. No escalation action fires on next-response
breaches.

### Business hours and SLA pause

Deadlines (`Case._sla_deadline` in `backend/cases/models.py`) walk forward through the org's
default `BusinessCalendar` (`add_business_hours` in `backend/business_hours/calendar.py`), skipping
closed windows and `BusinessHoliday` dates. If the org has no default calendar yet (or no open
weekday window), deadlines fall back to 24/7 wall-clock hours; opening **Settings > Business hours**
(`GET /api/business-hours/calendar/`) creates a default calendar set to Monday through Friday,
09:00 to 17:00 UTC (`_get_or_create_default` in `backend/business_hours/views.py`).

Moving a ticket into `Pending` stamps `sla_paused_at`; leaving `Pending` adds the elapsed wait to
`sla_paused_seconds` and clears `sla_paused_at` (`case_pre_save_sla_pause` in
`backend/cases/signals.py`). Total accumulated pause time shifts both deadlines forward verbatim.

An unanswered or unresolved ticket that has not yet breached is flagged **at risk**
(`is_sla_first_response_at_risk`, `is_sla_resolution_at_risk`) during the final 25% of its target
(`SLA_AT_RISK_FRACTION = 0.25`), walked through the same business calendar and pause shift
(`Case._is_at_risk`).

Note two places that use wall-clock elapsed time (`created_at + sla_hours`) instead of the
business calendar and pause shift: the `?sla_breached=true` queue filter (`apply_case_list_filters`
in `backend/cases/views.py`, Postgres-only raw SQL) and service analytics
(`backend/cases/analytics.py`). The Analytics page displays a notice when a business-hours
calendar is active so the difference is explicit.

### SLA escalations

The Celery beat task `cases.tasks.scan_for_breached_cases` (`backend/cases/tasks.py`) runs every
5 minutes (`crontab(minute="*/5")` in `backend/crm/celery.py`) and requires both a Celery worker
and a beat scheduler ([Background jobs](../architecture/background-jobs.md)).

For each org with Tickets available and at least one active `EscalationPolicy`, `_scan_org` checks
active, non-terminal tickets (`New`, `Assigned`, `Pending`) that:

- are past `first_response_sla_deadline` (with `first_response_at` still `null`) or past
  `resolution_sla_deadline` (with `resolved_at` still `null`),
- have `escalation_count < 3` (`ESCALATION_COUNT_CAP = 3`), and
- have not escalated within the last 60 minutes (`ESCALATION_COOLDOWN_MINUTES = 60`).

Each breach half fires only when the matching policy has a target profile set
(`first_response_target` or `resolution_target`). Actions (`_dispatch_breach`):

- `notify`: emails the target profile and all active members of `notify_team` (deduplicated) via
  `send_email_to_assigned_user`.
- `reassign`: replaces `case.assigned_to` with `[target_profile]`.
- `notify_and_reassign`: does both.

Each firing increments `escalation_count`, stamps `last_escalation_fired_at`, and records an
`ESCALATED` activity row.

## Approvals

Admin-configured `ApprovalRule` rows (`backend/cases/approvals.py`) gate closing
(`trigger_event="pre_close"`) and match optionally on `match_priority`, `match_case_type`, and
`match_team` (leaving all three empty matches every ticket). When several active rules match, the
rule with the most filters set (`specificity`) wins, breaking ties by newest `created_at`
(`find_matching_rule`). Deleting a rule that already has `Approval` history soft-disables it
(`is_active=False`) rather than hard-deleting it (`ApprovalRuleDetailView.delete` in
`backend/cases/approval_views.py`).

Filing a request (`POST /api/cases/<id>/request-approval/`, `CaseRequestApprovalView`) binds to an
explicit active matching `rule_id` or to `find_matching_rule(case, "pre_close")`, which is also
exposed on the ticket detail as `approval_rule`. A second pending request for the same ticket and
rule returns `409`.

An approval moves from `pending` to `approved`, `rejected`, or `cancelled`:

- **Approver pool**: `Approval.can_be_acted_on_by` (`backend/cases/approvals.py`) allows anyone
  named in `rule.approvers`, or any org admin (`is_org_admin`, including superusers) when
  `approver_role == "ADMIN"`. `MANAGER` is a reserved choice on `ApprovalRule` that matches no
  current `Profile.role` (`ADMIN` or `USER`), so an active `MANAGER` rule with no named `approvers`
  cannot be cleared; `/tickets/approvals` displays a warning if such a rule exists.
- **Separation of duties**: `ApprovalApproveView.post` and `ApprovalRejectView.post`
  (`backend/cases/approval_views.py`) forbid the requester from approving or rejecting their own
  request (`403`), with no admin exception. Rejecting requires a non-empty `reason`.
- **Withdrawing**: `POST /api/cases/approvals/<id>/cancel/` (`ApprovalCancelView.post`) allows the
  original requester or any org admin (`Approval.can_be_cancelled_by`).

In the web app, `/tickets/approvals` (`frontend/src/routes/(app)/tickets/approvals/+page.svelte`)
lists pending requests with inline Approve, Reject, and Withdraw actions driven by server-computed
`can_act`, `can_cancel`, and `is_own_request` (`ApprovalSerializer` in `backend/cases/serializer.py`),
followed by recently decided requests and the org's rules. Individual ticket pages render the same
panel inline whenever a rule matches or a request exists.

## Merging duplicates and parent/child trees

### Merging and unmerging

`POST /api/cases/<id>/merge/<into_id>/` (`CaseMergeView` in `backend/cases/merge_views.py`) merges
a duplicate (`source`) into a surviving ticket (`target`) in one locked transaction:

- Comments, attachments, and `EmailMessage` rows move from source to target.
- The source's `external_thread_id` and `alt_thread_ids` are appended to `target.alt_thread_ids`
  so future inbound email replies to the duplicate land on the target.
- The source becomes `status="Duplicate"`, `closed_on` is set to today in the org's timezone,
  `merged_into` points to the target, and `merge_record` captures every moved ID plus the source's
  prior status and `closed_on`.
- Merge chains are refused (`400`) if the target is already merged or the source is merged into a
  different ticket; repeating the exact same source-to-target merge is idempotent (`200`).

Once merged, opening `GET /api/cases/<id>/` returns a redirect payload naming `merged_into` (only
after the read check passes) unless `?show_merged=true` is passed. A merged ticket's status cannot
be changed by edits, board moves, bulk updates, or macros (`merged_status_refusal` in
`backend/cases/workflow.py`) until it is unmerged.

`POST /api/cases/<id>/unmerge/` (`CaseUnmergeView` in `backend/cases/unmerge_views.py`) uses
`merge_record` to move recorded comments, attachments, and emails still on the target back to the
source, strips the inherited thread IDs from the target, and restores the source's prior status
and `closed_on`.

### Parent/child trees and cascade close

A ticket can be linked under a `parent` via `POST /api/cases/<id>/link/` (`CaseLinkParentView` in
`backend/cases/parent_views.py`) or `PATCH` (`parent` field), and an umbrella ticket can set
`is_problem=True`. Both write paths call `check_parent_link` (`backend/cases/parent_guards.py`),
which refuses self-parenting, cycles, trees deeper than `Case.PARENT_MAX_DEPTH = 3` levels
(counting the moved ticket's own subtree), and linking to or from a `Duplicate` ticket.

`GET /api/cases/<id>/tree/` (`CaseTreeView`) walks up to the root and returns up to 3 levels. Any
node the caller cannot open stays in its position as a redacted placeholder (`name: null`,
`restricted: true`, carrying only `id`, `status`, and `is_active`). `parent_summary` on a ticket
redacts an unreadable parent the same way (`CaseSerializer.get_parent_summary`).

`POST /api/cases/<id>/close-with-children/` (`CaseCloseWithChildrenView`) closes a parent and,
when `cascade` is true (defaulting to `Org.auto_close_children_on_parent_close` if omitted; the
web confirm panel always submits the checkbox explicitly), closes every open, active, non-merged
descendant in one transaction, writing `PARENT_CLOSED_CASCADE` activities with the optional
`resolution_comment`. The cascade is all-or-nothing: if the caller lacks write access on any open
descendant, or any ticket in the cascade requires an ungranted approval, nothing is closed (`400`).

## Customer portal and customer emails

Customers sign in per org at `/api/portal/login/<org_id>/request/` and `.../verify/` using a
6-digit emailed code (10-minute expiry, burned after 5 wrong guesses) to receive a 24-hour
`typ: "portal"` bearer token with no refresh token ([Customer portal (API)](../api/customer-portal.md)).
Portal tokens are rejected outside `/api/portal/` with `403`, and deactivating the `Contact`
invalidates active tokens on the next request.

Portal contacts see only active tickets they are named on (`PortalBaseView._my_cases` in
`backend/cases/portal_views.py`, contact-scoped rather than account-scoped). They can create
tickets and post public replies (max 10,000 characters), and never see internal notes, staff names
(every staff reply shows as `"Support"`), assignees, teams, watchers, tags, or SLA fields.

Whenever a public comment is posted or a ticket changes status, `notify_portal_contacts`
(`backend/cases/tasks.py`) emails every active contact on the ticket who has an email address
(excluding the contact who wrote the reply, and suppressing status emails on unanswered web-form
tickets). Outbound emails carry threading headers (`Message-ID`, `In-Reply-To`, `References`), a
`[Case #xxxxxxxx]` subject tag, `Reply-To` pointed at the ticket's active SES inbound mailbox (or
the org's sole active SES ticket mailbox) when one is live (`_reply_to_mailbox`), and a portal
link (`/portal/cases/<id>?org=<org_id>`) that still requires sign-in.

## Time tracking and service analytics

- **Time tracking** (requires the **Timesheet** module; `backend/cases/time_views.py`): anyone with
  write access to a ticket can log manual entries (`POST /api/cases/<id>/time-entries/`, defaulting
  to `billable=False` with an optional typed `hourly_rate`) or start a live timer
  (`POST /api/cases/<id>/time-entries/start/`). Each person may have at most one running timer
  across all tickets and projects (`409` with the running entry's IDs if another is active). Celery
  beat runs `auto_stop_stale_timers` every 30 minutes (`backend/crm/celery.py`) and stops timers
  older than 12 hours (`TIME_ENTRY_AUTO_STOP_HOURS = 12`). Invoiced entries cannot be edited or
  deleted; org admins can bill unbilled billable entries for an account into a draft invoice via
  `POST /api/invoices/from-time-entries/` (requires **Invoices** and **Timesheet**; see
  [Projects](projects.md#bill-the-time)). On the ticket page, totals come from `time_summary`
  across everyone who logged time, while the entry rows follow each viewer's visibility.
- **Service analytics** (`/tickets/analytics`, `backend/cases/analytics.py`,
  `backend/cases/analytics_views.py`): the **Analytics** tab calls `GET /api/cases/analytics/service/`
  (admin-only, `403` for members; default 14-day window, `?days=` clamped to 1 to 90), alongside
  `/api/cases/csat/aggregate/` and `/api/cases/analytics/nrt/` aligned to the same start date
  (`getServiceAnalytics` in `frontend/src/lib/server/v2/service.ts`). It shows daily opened/closed
  volume (bucketed in the org's timezone), current backlog, median resolution hours, per-priority
  first-response and next-response attainment, case-type mix, CSAT average and distribution, and
  per-agent counts. The individual metric API endpoints
  (`/api/cases/analytics/{frt,nrt,mttr,backlog,agents,sla,drilldown,export}/` and
  `/api/cases/csat/aggregate/`) default to the last 30 days and are also readable by non-admins,
  narrowed through `visible_cases_qs`.

## Who sees what

Ticket access is defined in `backend/cases/access.py` as three distinct rules, where "org admin"
means `is_org_admin` (`backend/common/permissions.py`: `role == "ADMIN"` or a Django superuser
with an active profile in the org):

| Action | Allowed callers | Source |
| --- | --- | --- |
| Read a ticket (list, detail, board, activities, tree, export, watch) | Org admin, creator, assignee, or watcher | `visible_cases_qs`, `has_case_read_access` (`backend/cases/access.py`) |
| Write a ticket (edit, reply, board move, link/unlink parent or article, request approval, log time, start timer) | Org admin, creator, or assignee (watchers get `403`) | `writable_cases_qs`, `assert_case_write_access` (`backend/cases/access.py`) |
| Delete a ticket (single or bulk) | Org admin or creator (assignees get `403`) | `assert_case_delete_access` (`backend/cases/access.py`), `BulkDeleteCasesView` |
| Edit or delete a comment | Org admin or comment author (`request.profile == obj.commented_by`), on a readable ticket | `CaseCommentView` (`backend/cases/views.py`) |
| Delete an attachment | Org admin or uploader (`request.profile.user_id == obj.created_by_id`), on a readable ticket | `CaseAttachmentView` (`backend/cases/views.py`) |
| Merge or unmerge two tickets | Org admin, or the creator of **both** tickets | `can_merge_case`, `_can_merge` (`backend/cases/merge_views.py`) |
| View approvals inbox | Org admin, anyone who may read the ticket, anyone in the rule's approver pool, or the requester | `_visible_approvals` (`backend/cases/approval_views.py`) |
| Approve or reject an approval | In the rule's approver pool and **not** the requester (no admin exception) | `ApprovalApproveView`, `ApprovalRejectView` (`backend/cases/approval_views.py`) |
| Cancel (withdraw) an approval | Requester or org admin | `Approval.can_be_cancelled_by` (`backend/cases/approvals.py`) |
| View, edit, stop, or delete time entries | Owner or org admin (stopping your own timer does not re-check ticket write access) | `_visible_entry_qs`, `TimeEntryDetailView`, `TimeEntryStopView` (`backend/cases/time_views.py`) |
| Bill ticket time to an invoice | Org admin only | `InvoiceFromTimeEntriesView` (`backend/invoices/api_views.py`) |
| CSV import | Org admin or member with `has_sales_access` | `can_mass_import` (`backend/common/permissions.py`) |
| Service analytics dashboard (`/tickets/analytics`) | Org admin only (individual metric endpoints narrow members to `visible_cases_qs`) | `AnalyticsServiceView`, `_filtered_qs` (`backend/cases/analytics_views.py`) |
| Ticket configuration (pipelines, stages, routing rules, escalation policies, approval rules, reopen policy, business hours, mailboxes, org macros) | Writes require a human org admin (`may_configure`, excluding app members); reads are open to org members except `ReopenPolicyView.get` (admin-only) and admin-only fields on `InboundMailbox` (`topic_arn`, `has_webhook_secret`). `RoutingRuleTestView.post` requires `is_org_admin` | `may_configure` (`backend/common/permissions.py`), respective views |

A ticket the caller may not open, a ticket in another org, and a malformed UUID all return `404`
(`get_case_or_404`), never `403`. `403` is returned only when the caller may open the ticket (or
approval) but is not allowed to perform the requested write, delete, merge, or decision. In bulk
endpoints, unreadable ticket IDs are omitted from `results`, while readable tickets lacking
permission appear with `status: "no_access"`. On a surviving merged ticket, any merged-from source
the viewer cannot open has its `name` redacted (`CaseDetailView.get`).

## When Tickets is switched off

Switching **Tickets** off in **Settings > Apps** (`/settings/apps`, `change_modules` in
`backend/common/module_settings.py`) deletes nothing. Every ticket, comment, rule, and survey stays
in the database and returns unchanged when the module is switched back on.

### What blocks switching off

`_blockers` (`backend/common/module_settings.py`) refuses to switch Tickets off (`400`) while the
org still has:

- any published web form targeting tickets, or
- any active `InboundMailbox` with `creates="tickets"`.

Unpublish those forms and deactivate those mailboxes first so incoming submissions and emails are
not silently lost.

### In the web app

Tickets leaves the sidebar, mobile navigation, search, Today, and organization settings
(`isOn(modules, 'tickets')` in `frontend/src/lib/v2/modules.ts`). Opening any route under
`/tickets` or any ticket-only settings page (`/settings/routing`, `/settings/escalation`,
`/settings/business-hours`, `/settings/ticket-approvals`, `/settings/reopen`, `/settings/macros`)
is caught by `moduleGuard` (`frontend/src/lib/server/v2/modules.ts`) and renders the "Tickets is
switched off" screen (`frontend/src/routes/(app)/+error.svelte`), with a link to **Settings > Apps**
for admins.

`/settings/inbound-email` stays reachable while either Tickets or Leads is on (`mailboxesOn`), but
creating a ticket mailbox or re-activating one is refused while Tickets is off
(`InboundMailboxSerializer.validate` in `backend/cases/serializer.py`).

### In the API

Signed-in requests (session, personal access token, or organization API key) to any Tickets route
are intercepted before the view runs (`route_refusal` in `backend/common/modules.py`, called from
`backend/common/middleware/rls_context.py`) and answer `404`:

```json
{"detail": "Tickets is switched off for this organization.", "code": "module_off", "module": "tickets"}
```

Routes shared with other modules follow `NAMESPACE_MODULES` and `ROUTE_MODULES` in
`backend/common/modules.py`:

| Route | Needs |
| --- | --- |
| `/api/cases/...` (except solutions and mailboxes), `/api/business-hours/...`, `/api/macros/...` | Tickets |
| `/api/cases/solutions/...` | Knowledge base (stays reachable with Tickets off; `linked_cases` is `[]` and `case_count` is `0` in `backend/cases/solution_serializers.py`) |
| `/api/cases/<id>/solutions/...`, `/api/cases/<id>/solution-suggestions/` | Tickets and Knowledge base |
| `/api/cases/<id>/time-entries/...`, `/api/cases/<id>/time-summary/` | Tickets and Timesheet |
| `/api/cases/mailboxes/...`, `/api/cases/inbound/...` | Tickets or Leads |
| `/api/time-entries/...` | Timesheet, and Tickets or Projects |
| `/api/invoices/from-time-entries/` | Invoices, Timesheet, and Tickets (for account ticket time) or Projects |

Public, portal, and inbound entry points check `module_is_available` in their own views and answer
as they do for missing records without naming the module:

- **Customer portal tickets** (`/api/portal/cases/...`, `PortalBaseView.closed`): `404`
  `{"error": "Case not found"}`. Portal sign-in and published help articles keep working.
- **CSAT survey links** (`/api/public/csat/<token>/`, `_load_survey` in
  `backend/cases/csat_views.py`): `410` `{"error": "Survey link is no longer valid."}`.
- **Inbound email webhooks** (`backend/cases/inbound_views.py`): `404`
  `{"error": true, "errors": "Mailbox not found"}` on a ticket mailbox URL; the generated
  catch-all acknowledges `200` and drops the ticket recipient's mail.
- **Ticket web forms** (`backend/webforms/public_views.py`): `404` as for an unknown form;
  creating, pointing, or publishing a form for tickets is refused with `400`.

Across other surfaces, automation rules targeting tickets show as paused and do not run, saved
views for `cases` disappear and answer `404`, ticket webhook events stop emitting and cannot be
newly subscribed, and ticket interactions are excluded from lists and refused by ID
([Modules (API)](../api/modules.md#records-that-mention-an-off-module)).

### Background jobs, queued mail, and delete guards

- **Escalations start fresh**: while Tickets is off, `scan_for_breached_cases` skips the org
  (`_scan_org` in `backend/cases/tasks.py`). When Tickets is switched back on, `change_modules`
  records the timestamp in `Org.modules_on_at["tickets"]` (`module_on_since`), and `_scan_org`
  ignores any breach whose deadline fell before that timestamp so missed deadlines never trigger a
  backlog of escalations.
- **Queued customer emails are dropped**: if `send_csat_survey` or `notify_portal_contacts`
  (`backend/cases/tasks.py`) runs after Tickets has been switched off, it skips sending.
- **Deleting around hidden records (`409`)**: `delete_refusal` (`backend/common/module_deletes.py`)
  blocks deletes that would cascade into or hide off-module rows. While Tickets is off, deleting an
  `Account` that has tickets, or a `Profile` that has approvals, watched tickets, or saved replies,
  returns `409` naming the count and asking an admin to switch Tickets on first. Conversely, while
  Timesheet is off, deleting a ticket that has time entries returns `409`.

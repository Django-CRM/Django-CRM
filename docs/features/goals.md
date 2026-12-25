# Goals

A goal is a target and a period, aimed at the org, at one person or at a team. Closed-won deals
count towards it automatically, and it reports where it stands against the calendar rather than
only how far along it is: 59% is good in week two of a quarter and bad in week eleven. Goals are a
module, **Goals**, on for every org by default; an admin can switch it off in
[Modules](../getting-started/modules.md). It needs Pipeline, since the deals that count are won
deals.

The code is `backend/opportunity/models.py` (`SalesGoal`), the views are
`backend/opportunity/views/goal_views.py` and the daily milestone check is in
`backend/opportunity/tasks.py`. The API is in [Opportunities](../api/opportunities.md).

## The record

| Field | Notes |
| --- | --- |
| `name` | Required |
| `goal_type` | `REVENUE`, `DEALS_CLOSED` or `ACTIVITIES` |
| `target_value` | Required, more than 0 |
| `currency` | The org's currency by default. A `REVENUE` goal counts only the won deals in this currency, since there are no exchange rates |
| `period_type` | `MONTHLY` (default), `QUARTERLY`, `YEARLY` or `CUSTOM` |
| `period_start`, `period_end` | Required, the end after the start |
| `assigned_to` | One person, or empty |
| `team` | One team, or empty. A goal belongs to a person or to a team, never to both |
| `type_weights` | Optional multiplier per deal type, for `REVENUE` and `DEALS_CLOSED` |
| `is_active` | Default true. An inactive goal is left out of the leaderboard and of the milestone check |

An unassigned goal with no team is the whole org's.

### What counts

`REVENUE` and `DEALS_CLOSED` read the deals in won stages whose `closed_on` falls inside the
period, so the two differ only in unit: money in the goal's currency, or a count of deals.
`ACTIVITIES` counts activity logged in the period instead, and refuses `type_weights` on write
because there is no deal type to weigh.

A deal counts towards one person's goal or one team's when the deal has that person on its
assignees. A deal shared by two teammates still counts once: the membership test is on the deal's
id, not a join through the assignee table.

### Deal type weights

`type_weights` re-weighs a goal by the deal's type, as an object of type to multiplier:

```json
{"RENEWAL": 0.5, "NEW_BUSINESS": 1.5}
```

A type left out of the map, and a deal saved with no type at all, counts at its full value: an
unlisted type is a type nobody chose to re-weigh, not a type worth nothing. Weights are stored as
typed, so a bad one is refused with a `400` naming the type, rather than silently weighing nothing
on every later read. Multipliers must be numbers between 0 and 100.

## Progress and pace

`progress_value` is the amount counted so far and `progress_percent` the same as a percentage of
the target, capped at 100. `status` compares that percentage against how far through the period
today is:

| `status` | Meaning in the app |
| --- | --- |
| `completed` | The target is met |
| `on_track` | At or ahead of pace, or the period has not started |
| `at_risk` | Behind pace but within 20% of it |
| `behind` | More than 20% behind pace |

Once the period ends, the expected pace is pinned at 100, so a goal that finished short keeps
reporting `behind`. The web and phone pages therefore report a finished period as target met or
missed instead, and the goals page draws a pace marker on each bar so the gap between what is done
and what the date demands is visible at a glance.

Progress is computed when it is read, never stored: the deals behind it are themselves history,
since a won deal's `closed_on` does not move into or out of a finished window.

## Leaderboard

The leaderboard ranks the org's current goals that are active and assigned to a person, highest
attainment first. It shows `MONTHLY` goals by default; the API's `period_type` parameter picks
another period. It ranks on attainment against each person's own target rather than on
raw revenue, so a small territory can come first. Its
percentages stop at 100%; the history view shows the uncapped figure, such as 104%.

Ranks are assigned after narrowing, as below: a member sees their standing among the goals they may
read, not a position in a table they cannot see.

## Who sees what

Admins see every goal and are the only people who create, edit or delete one. Anyone else sees the
goals assigned to them and the goals of the teams they belong to, and reads them only: the web and
phone forms show an admins-only state rather than a disabled form. A goal the caller may not read
answers `404`, exactly as an id that does not exist does, on every verb, so ids cannot be probed.

The same rule narrows the leaderboard and the history: a member's board is their own standing and
their teams', not the org's. A [manager](managers.md) also reads the goals of each person in their
teams.

## History

`/goals/history` answers how finished periods actually went, one row per period and goal type, with
the target, the amount attained and the percentage. Grouping a period by itself pooled a revenue
target in currency with a deals-closed target in deals and printed the sum as money, so a period
holding a USD quota and a EUR quota is two rows, and so is one holding a revenue and a deals
target. It returns the last twelve periods unless `periods` asks for another number, at most 60,
so the scan behind it stays bounded on an org in its fifth year. Like the list and the
leaderboard, it is narrowed for a member to their own goals and their teams'.

## Milestones

A daily job emails the people a goal belongs to when it reaches 50%, 90% and 100%: the goal's
assignee, else the team's active members, else the org's admins. Each milestone is announced once,
and a goal that jumps straight to 100% marks all three as announced rather than sending three
emails. Switching Goals off stops these emails; switching it back on marks the milestones already
reached as announced, without sending anything, so only progress made from then on sends an email.

The check runs once a day at 09:15 server time (UTC by default). Each org's current date is worked
out in its own timezone, so a quarter ends when it ends where the org is.

## When Goals is off

Every menu entry for Goals leaves, the dashboard's goal summary empties, and the API answers as it
does for an off module. Switching Goals off does not delete the goals, and switching it back on
brings them back with their progress intact.

# Notifications

BottleCRM tells you when something needs you. Every notification is kept in the app: the bell on
the web, and **Notifications** on the phone. Some also reach your Android phone as a push, and
some also send an email.

## What you are told about

| Notification | Who gets it | Phone |
| --- | --- | --- |
| **New task assigned** | each person newly put on a task | Yes |
| **New ticket assigned** | each person newly put on a ticket | Yes |
| **A ticket is due soon** | the people on it, else the admins, when its [policy](tickets.md#warnings-before-a-deadline) warns | Yes |
| **A ticket is overdue** | whoever its [escalation policy](tickets.md#sla-escalations) notifies, also by email | Yes |
| **You are mentioned** | the person named with `@` in a ticket comment | Yes |
| **New comment** | everyone else watching the ticket | No |
| **Estimate approval asked for** | everyone who can [approve it](estimate-approvals.md) | Yes |
| **Estimate approved or not approved** | the person who asked | Yes |
| **Estimate accepted or declined by the client** | the estimate's people, else the admins | Yes |
| **Lead alerts** | see [Lead alerts](lead-alerts.md) | Yes |

Automation rules, project budgets, retainer invoices and BottleCRM Support also write
notifications. Those stay in the app.

Task and ticket assignments, and pushes for anything but leads, are new in django-crm 1.66.0.
The two ticket deadline notifications are new in 1.67.0.

## When you are not told

- You are never told about something you did yourself. An automation rule is not a person: everyone
  it assigns is told, even the member whose edit set the rule off.
- Saving a task or ticket with the same people on it tells nobody.
- A bulk edit, a ticket import, sample data and joining a team that is already on records tell
  nobody in the app. The assignment emails for a bulk edit still go.
- Someone who cannot sign in is not told about an assignment.
- Cards on a task board send an email when assigned, and no notification.
- From 1.83.0, the assignment emails follow the same rule as the notifications: you are not emailed
  about a record you put on yourself. An automation rule still emails everyone it assigns.

## Choosing what reaches your phone

Your profile has a switch for each kind of alert: **Leads**, **Tasks**, **Tickets** and
**Estimates**. They start on, they are separate in each organization you belong to, and only you
can change them. A switch shows while its module is on. Turning one off stops the push and keeps
the notification in the app.

Pushes need the Android app, and your permission for it to show notifications. A push carries the
name of the record and of the person who acted. It never carries the text of a comment or an
approval note. Pushes pass through Google's Firebase Cloud Messaging.

On your own server, push is off until you set it up: see
[Turning push on](lead-alerts.md#turning-push-on-for-a-self-hosted-server).

## For developers

`tell` and `tell_assigned` in `backend/common/alerts.py` write the notification and queue the push.
A new kind of alert needs its switch in `push_switch` in `backend/common/push.py`. Wrap a bulk
write in `quiet()`.

The API is `GET /api/notifications/`. The assignment rows have `verb` `task.assigned` or
`case.assigned`, and a `link` of `/tasks/<id>` or `/tickets/<id>`. The switches are
`task_alerts_push`, `ticket_alerts_push` and `estimate_alerts_push` on `GET` and `PATCH
/api/profile/`.

The deadline rows have `verb` `case.due_soon` or `case.overdue`. Their `data.deadline` is
`first_response` or `resolution`, and `case.due_soon` also has `data.due_at`.

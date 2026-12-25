# Tasks

A task is one thing to do: a title, a status, a priority, an optional due date, and the people it is
assigned to. It can stand alone or hang off one record, such as a deal or a ticket. Tasks are a
module, **Tasks**, on for every org by default; an admin can switch it off in
[Modules](../getting-started/modules.md). The module also covers [boards](#boards), whose cards are
separate records and not tasks.

The models are in `backend/tasks/models.py`, the access rules in `backend/tasks/access.py` and the
views in `backend/tasks/views/`. The web pages are `frontend/src/routes/(app)/tasks/`. The API is in
[Tasks](../api/tasks.md).

## The record

| Field | Notes |
| --- | --- |
| `title` | Required, up to 200 characters |
| `status` | `New`, `In Progress` or `Completed`. The web form starts at `New` |
| `priority` | `Low`, `Medium` or `High`. The web form starts at `Medium` |
| `due_date` | Optional, a day with no time |
| `description` | Optional. The forms call it **Note** |
| `account`, `opportunity`, `case`, `lead`, `project` | What the task is attached to: one of them, or none. See [Attaching a task](#attaching-a-task) |
| `parent` | The main task, on a subtask. See [Subtasks](#subtasks) |
| `assigned_to` | Any number of people, or nobody |
| `contacts` | The people the task is about: any number of contacts, or nobody. The web form calls it **Who it is about**, the phone form **About**. They show at the top of the task's page and link to the person |
| `teams`, `tags` | On the web, set from the list's [bulk actions](#changing-many-at-once) |
| `custom_fields` | The org's own fields for tasks |

A task has no finished date of its own. **Change history**, at the end of its page, shows who
changed what and when, its status included; see [Change history](../api/change-history.md).

A task's page also holds comments and files, up to 25 MB each. Anyone who can open the task can add
them. A comment can be changed or deleted by its author or an admin, and a file deleted by whoever
uploaded it or an admin (`TaskCommentView` and `TaskAttachmentView` in
`backend/tasks/views/task_views.py`). The web page only adds them; the phone app can also delete.

### Attaching a task

A task is attached to at most one account, deal, ticket, lead or project. The forms ask once, under
**Attached to** on the web, and the API refuses a second one with a `400`
(`TaskCreateSerializer.validate` in `backend/tasks/serializer.py`). You can attach a task only to a
record you can open. The web form offers open deals only.

Deleting the record keeps the task and clears the link. If the record's module is switched off, the
link is hidden but kept, and it comes back with the module.

An open deal shows its earliest unfinished task that you can open as its next step; see
[Pipeline](pipeline.md). A project lists its tasks on its own **Tasks** tab, and time logged on the
project can name one of them; see [Projects](projects.md).

### Subtasks

A task can have subtasks, added on its page. Each is a task of its own, with its own status, due
date and assignees. There is one level: a subtask cannot have subtasks (`Task.clean` in
`backend/tasks/models.py`). It is always attached to the same record as its main task, and it cannot
be moved to another one. Finishing the main task leaves its subtasks as they are.

### Assigning a task

Everyone newly added to a task gets an email with a link to it, including you if you add yourself
(`notify_newly_assigned` in `backend/tasks/updates.py`). People already on it are not emailed again.

An admin can pick any active member. For anyone else, **Assign to** on the web lists only the people
whose role is admin (`TaskListView.get_context_data` and `TaskDetailView.get_context_data`), a
[manager's](managers.md) own teams for a manager, plus whoever is already on the task. Taking a name off removes that person; someone who takes themselves
off can then open the task only if they are an admin, created it or can open its main task. The
phone app's picker and **Reassign** in the [bulk actions](#changing-many-at-once) list every active
member, for everyone.

## Who can see, edit and delete a task

| | Admin | Creator | Assignee | Anyone else in the org |
| --- | --- | --- | --- | --- |
| See it, edit it, comment on it | Yes | Yes | Yes | No |
| Delete it | Yes | Yes | No | No |

The rules are `has_task_access` and `has_task_delete_access` in `backend/tasks/access.py`. There is
no read-only access: whoever can open a task can change it. The [manager](managers.md) of a creator or
assignee can see and edit it too, and not delete it. Adding a team to a task does not let the
team's members see it, and neither does being able to open the record it is attached to.

Whoever can open a main task can open and edit its subtasks, and its creator can delete them. It
does not work the other way: someone assigned only a subtask sees the main task's title but cannot
open it.

On the web, the **Delete** button on a task's page shows for admins only. A creator who is not an
admin can delete the task from the list's bulk actions or from the phone app.

A deleted task stays in the [recycle bin](recycle-bin.md) for 30 days. If it has subtasks, its page
asks whether to delete them too or keep them as tasks of their own.

## The list

The web list opens on unfinished tasks. **Open tasks**, **My tasks** and **All tasks** switch the
view, and **Filter** narrows it by owner, priority, status and due date. The circle on a row marks
the task `Completed`; on a finished task it sets the status back to `New`, even if it was
`In Progress` before.

A subtask has no row of its own while its main task is in the same results; the main task's row says
how many of its subtasks are done. An open subtask of a finished main task keeps its row, and a due
date filter lists every task due then, subtasks included.

The four figures at the top count every task that matches the filters and that you can see, not only
the rows on screen:

| Figure | Counts |
| --- | --- |
| Overdue | Unfinished, due before today |
| Due this week | Unfinished, due from today to seven days ahead |
| Open | Unfinished, without the subtasks that have no row of their own |
| No due date | Unfinished with no due date. These never become overdue |

The other three count every subtask. "Today" is the current day in the org's timezone.

The page loads at most 50 tasks and has no next page. In the default view the finished ones are
taken out after loading, so it can show fewer than 50 rows while more open tasks exist; the line
under the table says how many of them are showing. The phone app loads more as you scroll. Although
the web page says **Newest first**, the API sorts by the task's id, which is random
(`matching_tasks` in `backend/tasks/views/task_views.py`). Use the filters to find a task that
is not on screen.

Tasks that are overdue or due today also appear on Today, for the people who can open them.

### Changing many at once

Tick rows to reassign them, set their status, add or remove tags, add them to a team, or delete
them. **Reassign** replaces everyone on the tasks with the one person you pick. Tick the box in the
header and **Select all** offers every match, up to 2,000. Each task is checked on its own, so
deleting a mixed selection leaves the ones you may not delete. Deleting this way keeps the subtasks
of a deleted task.

## The calendar

**Calendar** shows one month of tasks, each on its due date, finished ones struck through. It has
the tasks you can open, subtasks included, so an admin gets the whole org's. A task with no due date
is not on it. A day shows four tasks and then a count of the rest, and the page loads at most 250
tasks. On a narrow screen it becomes a list of the days that have tasks. The calendar is read-only:
open a task to change it.

### The calendar feed

The feed puts your tasks in Google Calendar, Outlook or Apple Calendar. Turn it on under
**Profile**, then **Calendar feed** (`/profile/calendar-feed`), and subscribe to the URL it gives
you. The URL is shown once. If you lose it, regenerate it, which stops the old one.

- It carries unfinished tasks you created or are assigned to, due from 90 days ago to 365 days
  ahead. This holds for admins too: their feed is their own tasks, not the org's.
- Each task is an all-day event with its title, its priority and a link back. The note and the
  names of linked records are never sent.
- The calendar app decides how often to refresh, so a change can take hours to appear.
- Anyone who has the URL can read those titles without signing in. Regenerate it if it leaks, or
  turn the feed off.

The feed is `PublicCalendarFeedView` in `backend/common/views/calendar_feed_views.py`.

## Boards

**Boards** is a separate tool that shares the module. A card on a board is not a task: it is a
`BoardTask`, in its own table. It never appears in the task list, the calendar, the feed or on
Today, and finishing one does nothing to the other.

| | Task | Board card |
| --- | --- | --- |
| Progress | Its status | The column it is in |
| Priority | Low, Medium, High | Low, Medium, High, Urgent |
| Who sees it | Admins, its creator, its assignees | The board's owner and members. An org admin who is not on the board cannot open it |
| Who deletes it | Admins and its creator | Anyone on the board |
| Who it can be assigned to | Any active member of the org | People on the board |

Anyone can create a board. They become its owner, and it starts with the columns To Do, In Progress
and Done. Anyone on a board can add and move cards. Adding a column takes the board's `owner` or
`admin` role, and only the owner can delete the board. These checks are in
`backend/tasks/views/board_views.py`.

What the apps can do with a board is limited:

- The web offers **Create board** only while you have none. The phone app can add more.
- No page or API route adds people to a board. A server administrator does it in the Django admin.
- Columns cannot be renamed or removed in the apps or through the API.
- A new card takes a title, a description and a priority. Its due date and assignees are set through
  the API. Cards are deleted from the phone app or through the API.
- Moving a card to Done does not complete it. Completion is a separate date that neither the apps
  nor the API can set, so the web board keeps counting the card as open and says so on the card.
- A column's card limit is a warning. The board marks a column that is over it, and still accepts
  cards.

The **By status** view on a project's **Tasks** tab is not a board: it shows the project's real
tasks in columns.

## When Tasks is off

Tasks leaves the menus and Today, and its pages say the module is switched off. The API answers
`404` for tasks and boards alike (`route_refusal` in `backend/common/modules.py`). Also:

- Calendar feeds answer `404`, so subscribed calendars stop updating. The URL is kept and works
  again when the module is back on.
- Deals stop showing a next step, and projects lose their Tasks tab.
- Automation rules that watch tasks are paused, and **Create a task** steps are skipped.
- No task webhooks are sent.
- A person who owns a board or is a member of one cannot be deleted until Tasks is back on, because
  that would remove the board or the membership unseen.

Nothing is deleted. Switching Tasks back on brings back every task, board and card as it was.

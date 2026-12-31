# Managers

A manager is a team lead: a member who also works on the records of the people in their teams. Use
it when a sales or support lead needs to see and move their team's work without becoming an admin of
the whole organization. It is available from 1.61.0.

| | Member | Manager | Admin |
| --- | --- | --- | --- |
| Records they see and edit | Their own | Their own and their teams' | All |
| Records they delete | The ones they created | The ones they created | All |
| Settings, billing, people and roles | No | No | Yes |

"Their own" means created by them or assigned to them.

## Making somebody a manager

An admin does two things:

1. On **Team**, press **Make manager** on the person's row, or pick **Manager** when inviting them.
   On the phone, it is in the menu on the person's row.
2. On the same page, under **Teams**, press **New team** or **Edit** and tick the manager and the
   people they lead. A manager in no team works like a member.

Joining a team also adds a person to the records that team is already on, and leaving it, or
deleting the team, takes them off.

Nobody is a manager until an admin says so, and nobody can change their own role.

## What a manager reaches

Everybody in every team the manager belongs to counts, including people who have been deactivated,
so the work of somebody who left is still covered. Taking a person out of the team ends the
manager's access to their records at once. Being in the same team gives an ordinary member nothing
extra.

It covers leads, contacts, accounts, deals, tasks and subtasks, tickets, projects, invoices,
estimates and recurring invoices, everywhere those records appear: lists, boards, search, exports
and the record itself. A manager also sees their teams' goals and the goals of each person in them,
and a row for each of those people on **Response time** and **Outcomes**.

These stay as they were for everyone:

- **Deleting** a record is for admins and whoever created it.
- **Documents**, task boards, time entries, the calendar feed and the morning email stay personal.
- **Reports for admins**, such as invoice reports, stay with admins.
- **Watching** a ticket shows it to the watcher, not to the watcher's manager.

## Approving tickets

An [approval rule](tickets.md#approvals) with **Manager** as its approver role is cleared by the
manager of the person the ticket belongs to: one who may edit that ticket. No manager can clear a
ticket that is outside all of their teams, so name approvers on the rule as well. As with every
rule, nobody approves their own request.

## Approving estimates

An [estimate approval rule](estimate-approvals.md) approved by a manager works the same way: the
manager of the team the estimate belongs to approves it, and never their own request.

## For developers

The rule is `reach(profile)` in `backend/common/permissions.py`: the people whose records the caller
works on. Each module's access rule asks it. See
[Permissions and roles](../architecture/permissions-and-roles.md#roles).

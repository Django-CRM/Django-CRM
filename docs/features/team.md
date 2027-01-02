# Team

**Team** is where an organization admin controls who belongs to the organization, what each
person's role is, and which teams they are in. It lists everybody in the organization, active and
deactivated. On the web each row shows their role, teams, API tokens and last sign-in time, and
the summary at the top counts active people, admins, people who have never signed in and
deactivated people.

Only admins can use it. On the web it is **Team and access** in the sidebar; on the phone it is
**More > Team**. Everybody else who opens it sees an **Admins only** message.

The code is `backend/common/views/user_views.py` for people, roles and status, and
`backend/common/views/team_views.py` for teams. Team membership changes reach records through
`update_team_users` and `remove_users` in `backend/common/tasks.py`.

## Roles

There are three roles. A manager is a team lead; [Managers](managers.md) covers that role in
detail. In the table, "their own" means records they created or are assigned to.

| | Admin | Manager | User |
| --- | --- | --- | --- |
| See and edit records | Every record in the organization | Their own, and the records of everyone in their teams | Their own |
| Delete records | Any record | Only records they created | Only records they created |
| Invite people, change roles, deactivate people, edit teams, change settings and billing | Yes | No | No |

A manager in no team has the same reach as a user. Some records are also shared directly, such as
a document shared with a person or a team, or a ticket somebody watches; those follow their own
rules. See [Permissions and roles](../architecture/permissions-and-roles.md) for the full rules.

## Inviting somebody

On the web, choose **Invite** on the Team page. On the phone, tap the **Invite** button. Enter the
email address, pick a role (User by default) and choose **Send invite**.

The person is added to the organization straight away and appears in the list as a member who has
never signed in. From django-crm 1.79.0 they get an email that says who added them, with a link to
the sign-in page; before it, you had to tell them yourself. They sign in with that email address,
using Google or an email sign-in link or code, and can then open this organization. These emails
count toward the [limit on emails a person sends](../reference/environment-variables.md).

If the address already has a BottleCRM account, even one in another organization, the app adds a
membership in this organization to the same account. It does not make a second account, and it
does not change that person's name, picture, password or any role they hold in another
organization. If they are already a member of this organization, the app refuses the invite.

## Changing a role

On the web, use **Make user**, **Make manager** or **Make admin** on the person's row. On the
phone, open the menu on their row. The buttons offered are the roles they do not already hold.

Their role changes at once. Their teams and the records they created or are assigned to stay as
they are, and what they can see and edit follows the new role. No email is sent.

Nobody can change their own role, including an admin. The organization must keep at least one
active admin, so the last active admin cannot be demoted or deactivated. Ask another admin for a
change on your own row.

## Deactivating somebody

Choose **Deactivate** on the person's row on the web, or in their row's menu on the phone. They
move to the deactivated list, and **Reactivate** puts them back. Your own row has no controls;
another admin has to make the change.

Deactivation applies to this organization only. Somebody who also belongs to another organization
can still sign in there. While deactivated, they cannot sign in to this organization or use API
tokens for it.

Their role, their teams, and the records they created or were assigned to do not change:

- Records assigned to them stay assigned to them, and records they created keep them as the
  creator. Admins still see those records, and a manager of one of their teams still sees the
  records of people in that team.
- They cannot be chosen for new assignments. Reassign their records if somebody else should take
  them over.
- They stay in their teams, and the Team page keeps listing them with a **Deactivated** mark.
- Their API tokens stop working while they are deactivated, but they are not revoked. Reactivating
  them makes any unrevoked, unexpired token work again. The Team page shows a warning when a
  deactivated person still has tokens; an admin can revoke them under **Settings > API tokens**.

The last active admin cannot be deactivated.

## Teams

A team is a named group of people in the organization. On the Team page, **New team** asks for a
name and members, and **Edit** changes either. Team names must be different within an
organization. On the web, the lists for leads, contacts, accounts, deals and tasks have **Add to
a team** in their bulk actions; the phone app's deal form has a **Teams** picker. A document can
be shared with a team when it is uploaded or edited.

Adding a team to a record links the record to that team. For leads, contacts, accounts, deals,
tickets, tasks and invoices this does not assign the team's members to the record and does not let
them open it: use the record's **Assigned to** list for the people who should work on it. Tickets
also use their teams for routing and approval rules, and converting a lead copies its teams to the
account and deal it creates. Documents are different: sharing a document with a team lets every
member of that team open it.

Changing who is in a team changes the records that team is on:

- Adding somebody to a team adds them as an assignee on every account, contact, lead, deal, ticket,
  task and invoice the team is on. On a document it adds them to the people the document is shared
  with.
- Taking somebody off a team removes them from those records, unless another team on the same
  record still includes them.
- Deactivated people are not added when a team's membership changes, but taking a deactivated
  person off a team still removes them from the team's records.

For the other record types, adding a team to a record does not add the team's existing members as
assignees; only a later change to the team's membership does. If the team is on no records,
changing its members changes only the team.

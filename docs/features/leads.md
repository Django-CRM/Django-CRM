# Leads

A lead is a person you are trying to reach and, if it goes well, convert: a name, a way to contact
them, and what you know about the deal so far.

The code is `backend/leads/` (`models.py` holds `Lead`, `LeadPipeline` and `LeadStage`; the views
are in `views/`), and the API is in [Leads](../api/leads.md).

## Adding one

**New lead** on the leads page opens the form. First and last name are optional, but an email
must be one no other lead in the org uses, since one address is one lead. A lead can also arrive
from a [web form](lead-capture.md) or the API instead of by hand.

The rest of the form follows the sales pipeline: status, source (from the org's own lead sources,
**Settings, Lead sources**), rating, the contact details, the estimated amount, the probability,
the expected close date, who it is assigned to, tags and teams, and the org's custom fields.

## The list and the board

**Leads** lists the open leads, with the count open and how many have not been worked for more
than a week. The view switch offers Preview, Table and Board. The filters cover status, source,
rating, tags, the person a lead is assigned to, the dates and the org's custom fields; like every
list, the address holds the filters, so a filtered list can be shared or kept as a
[named view](saved-views.md).

Select rows for the bulk actions: assign, set status, add or remove tags, add to a team, delete.
The **More** menu also holds import, export and **Make a report**.

The **board** shows leads in columns. By default the columns are the statuses. An admin can
instead define a pipeline of stages under **Settings, Lead pipelines**, where each stage names
the status a lead takes when it enters the stage. Drag a card between columns to change its stage
or status.

Waiting for a first reply, scoring and alerts have their own pages:
[Answering leads](answering-leads.md), [Lead scoring](lead-scoring.md) and
[Lead alerts](lead-alerts.md).

## The lead page

The lead page shows the lead's details, the activity on it (comments, attachments and the
interactions that came before), a panel for duplicates of the same person, and the Convert card.
From here a person can edit the lead, remove it, and convert it.

## Converting a lead

**Convert lead** creates an account, a contact and, when the deals module is on, one deal (worth
the lead's estimated amount, when it has one). An account with the same name is reused; the
contact is matched by the lead's email, or made new when there is no match. Tags, assignees and teams are copied, and comments,
attachments and interactions move with the work.

The lead itself stays linked and its status becomes converted, so it leaves the working list.
The conversion cannot be undone, from the app or the API. A lead needs an email address or a phone
number first, because the contact is made from it. With only a phone number a new contact is always
made, since two people can share a number.

## Who sees and changes a lead

Admins see every lead in the org. Everyone else sees the leads assigned to them or created by
them, and a [manager](managers.md) also sees the leads of their teams. The same rule covers the
list, the board, the lead page, comments and attachments: a lead a person may not see answers as
if it did not exist.

Deleting is narrower: only an admin or the lead's creator can delete it. An assignee can open and
edit a lead but not delete it. Converting is open to everyone who can open the lead: its creator, an
assignee, their manager and an admin.

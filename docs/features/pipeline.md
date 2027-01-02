# Pipeline

A deal is a sale you are working on: who it is with, what it is worth, when you expect it to close
and which stage it has reached. Stages belong to a pipeline, and each org sets up its own. The
Pipeline page shows deals as a list or as a board, and marks the ones that have sat in a stage for
too long.

Pipeline is a module, **Pipeline**, on for every org by default; an admin can switch it off in
[Modules](../getting-started/modules.md). [Goals](goals.md) needs it, since the deals that count
towards a goal are won deals.

The models are in `backend/opportunity/models.py` (`Opportunity`, `DealPipeline`, `DealStage`,
`OpportunityLineItem`), and the rules for who may open a deal are in
`backend/opportunity/access.py`. The web pages are `frontend/src/routes/(app)/pipeline/` and
`frontend/src/routes/(app)/settings/deal-pipelines/`. In the code and the API a deal is an
*opportunity*; the API is in [Opportunities](../api/opportunities.md).

## The deal

| Field | Notes |
| --- | --- |
| `name` | Required, and unique in the org, ignoring case |
| `account` | The company the deal is with. You can only pick an account you can open, or add one with **New account** under the picker |
| `pipeline`, `stage` | Where the deal is. A new deal starts in the default pipeline, on its first open stage, unless you choose otherwise |
| `amount` | What the deal is worth, 0 or more. Worked out from the [line items](#line-items) when there are any |
| `currency` | The deal's currency. A deal with none counts in the org's default currency in the totals |
| `probability` | The chance of winning, 0 to 100. See [Probability](#probability) |
| `closed_on` | The expected close date while the deal is open, and the date it closed once it is won or lost |
| `opportunity_type` | New Business, Existing Business, Renewal, Upsell or Cross-sell |
| `lead_source` | One of the org's lead sources |
| `assigned_to`, `teams` | The people and teams on the deal. Only the people get [access](#who-sees-what) from it |
| `contacts`, `tags`, `description` | The people you are dealing with, tags and notes |
| `closed_by` | Set by the server when the deal is won or lost |

An org's own custom fields appear on the deal as well.

The web form for a new deal asks for a name, an account, an amount, an expected close date and a
stage, and makes you the owner. It asks for more than the API does, which requires only `name`. It
offers open stages only: a deal is won or lost after it exists.

[Converting a lead](../api/leads.md) also creates a deal, in Qualification, with the lead's amount,
close date, source, assignees, teams and tags.

## Pipelines and stages

Every org has one default pipeline, called **Sales** until it is renamed. A deal that names no
pipeline lands in it, so it cannot be deleted. A new pipeline starts with the same six stages:

| Stage | Kind | Expected days | Probability |
| --- | --- | --- | --- |
| Prospecting | Open | 14 | 10% |
| Qualification | Open | 14 | 25% |
| Proposal | Open | 10 | 50% |
| Negotiation | Open | 10 | 75% |
| Closed Won | Won | | 100% |
| Closed Lost | Lost | | 0% |

A stage's **kind** is what it means, and its name is only what it is called. Goals, reports and
invoicing read the kind, so renaming "Closed Won" to "Signed" changes the words and not the numbers.

Admins change pipelines in **Settings > Deal pipelines**: add, rename or delete a pipeline, and add,
edit, reorder or delete its stages. Everyone else can see the page but not change it. Some changes
are refused, so that no deal is left without a stage:

- Every pipeline keeps at least one open, one won and one lost stage.
- A stage that still holds deals cannot be deleted, and its kind cannot be changed.
- A pipeline that still holds deals cannot be deleted.
- Two stages of one pipeline cannot share a name, and neither can two pipelines.

### Steps to finish

An open stage can list the steps to finish before a deal moves on, such as "Budget confirmed" or
"Demo given". Admins add up to 20 to a stage in **Settings > Deal pipelines**, on the web or the
phone. The deal's page shows the steps of the stage it is in, and anyone who can open the deal ticks
them off. Each tick shows who did it and when, and can be taken back.

On the board, on the web and the phone, a deal's card says how many of those steps are done, such
as "1 of 3 steps", so you can see what is left before you try to move it. A card in a stage without
steps says nothing about them.

A deal with steps left cannot move to a later stage or be won, whoever moves it and however: its
page, the edit form, the board, a bulk edit, an automation rule or the API. The refusal names what is
left. A move that skips stages needs their steps too, and winning needs the steps of every open stage
from the one the deal is in, so those can only be ticked by going through each stage.

These are never held up:

- Moving back to an earlier stage, or to a lost one.
- Moving to another pipeline.
- Reopening a closed deal, or creating one straight in a later stage.
- Moving within the same stage, or editing anything else.

Renaming or reordering a step keeps its ticks. A step you add later has to be done by the deals
already in that stage. Turning a stage into a won or lost one removes its steps.

You can move a deal to another pipeline from its edit form. The form then picks the new pipeline's
first open stage; the API asks you to name a stage there.

### Probability

A deal saved with a probability of 0, or none, takes the one in the table above. An open stage you
add yourself has no probability of its own, so a deal there stays at 0% until somebody types one.

Moving a card to another column on the board resets the probability to the new stage's. The web edit
form and the bulk **Set stage** action do not: a deal at 75% that is won that way still says 75%,
and still counts at 75% in the weighted total, unless you change the probability too.

## The list and the board

Both views show only the deals you may open. The header counts them and shows their total value,
their weighted value (each amount times its probability) and how many are stalled. Amounts in
different currencies are shown side by side and never added up, since there are no exchange rates.

**The list** covers every pipeline, or the one you pick, and includes won and lost deals. Its
presets are **Open deals**, **Mine**, **Stalled** and **All deals**, and you can filter by owner,
stage, source, value and tag. It loads 25 deals and sorts those by value, so when more match, filter
or export to see the rest. Select rows to change several deals at once: the assignee, stage, tags or
team.

**The board** shows one pipeline at a time, with a column for each of its open stages. Won and lost
deals are not on the web board. Drag a card to another column to change its stage, or up and down to
reorder it. A column shows at most 100 cards and says when there are more. The board filters by
owner and tag only, so switching to it from the list drops the other filters. The phone app's board
has won columns too, and leaves out only the lost ones.

While Tasks is on, an open deal in either view shows its next step: the earliest unfinished task on
it that you can open, or **No next step**.

**Export** downloads the deals the current view matches as a CSV file, not only the ones on screen.

## Importing deals

To bring deals in from a spreadsheet or another CRM, open the pipeline, choose **More**, then
**Import**, and pick an `.xlsx` or `.csv` file. On the phone, use the arrows button above the list.
You check how the columns match before anything is saved.

- A company named in the file is linked by its name, and added if it is new.
- Contacts are linked by email. They are not added, so import them first.
- A stage column is matched to your stages by name. A status column saying open, won or lost works too.
- A deal whose name you already have is skipped, so importing the same file twice is safe.

Admins and members with sales access can import. See [CSV import](../integrations/csv-import.md#companies-and-deals)
for the details.

## The forecast

**Forecast**, on the Pipeline page and in the phone app's More menu, shows what your deals should
bring in from three months back to five months ahead. A deal counts in the month of its close date.
Each month has three figures:

| Figure | What it adds up |
| --- | --- |
| Won | Deals won |
| Expected | Won, plus each open deal's amount times its [probability](#probability) |
| Best case | Won, plus every open deal in full |

Lost deals count in none of them, and different currencies are never added up. Past months show only
what was won: the forecast is worked out fresh each time, so what an earlier month was expected to
bring in is not kept.

Open deals that no month can count are named above the months: those still open after the month they
were due, and those with no close date. Update the close date to bring one back in.

Admins also see one month split by the people assigned, and can pick which month. A deal shared by
two people counts in full for both, so the rows can add up to more than the month. Everyone else
sees figures for the deals they can open, with no split by person.


A deal is won or lost by moving it to a stage of that kind. On its page, on the web or the phone,
choose the stage and check the day it closed, which is filled in with today. The web edit form and
the list's **Set stage** do it too, and on the phone you can drag its card to the won column.

| Moving to | Needs |
| --- | --- |
| A won stage | A close date, and an amount above 0 |
| A lost stage | A close date |

The day matters: a deal counts in the month it closed. The edit form refuses to save without a close
date, and a bulk change that picks no day fills in today only when the deal has none, keeping the
date it has otherwise, so check there that an expected date is still right. Nothing fills in a
missing amount: the move to a won stage is refused.

`closed_by` records who closed the deal. Saving the edit form of a deal that is already closed
records whoever saved it last. Moving a deal back to an open stage reopens it. On the board or in
bulk that clears `closed_by`; the edit form leaves it. The close date stays either way.

A won deal counts towards [goals](goals.md). It also offers **Create invoice**, which copies its
line items to a draft [invoice](invoices.md), and **Start a project**, which opens the new
[project](projects.md) form. Each shows only while its module is on. To create the invoice, the
deal needs at least one line item, an account you can open and a contact you can open.

## Line items

Line items are the products or services in the deal. Each has a name, a quantity, a unit price and
an optional discount, either a percentage or a fixed amount. A line for a product takes the
product's name and price when you leave them out. There is no tax on a deal's lines.

- The quantity must be above 0, and the price cannot be negative.
- A discount cannot be negative, and cannot take off more than the line is worth.

As soon as a deal has a line item, its amount is the sum of the lines after discounts
(`Opportunity.recalculate_amount`), and typing a different amount is refused. Deleting the last line
sets the amount to 0 and lets you type it again.

The web and phone apps show line items but have no form to add or change them. That is done through
the API, at `/api/opportunities/<id>/line-items/`.

## Stalled deals

Each open stage can say how many days a deal is expected to spend in it (**Rotting after**) and,
optionally, an earlier day to warn on (**Warn after**). The days count from when the deal entered
the stage:

| Health | API | When |
| --- | --- | --- |
| On pace | `green` | Before the warning day |
| Past expected | `yellow` | From the warning day, or from the expected days when no warning is set |
| Stalled | `red` | From one and a half times the expected days, rounded up |

So in Proposal, expected to take 10 days, a deal is past expected on day 10 and stalled on day 15. A
stage with no expected days never stalls a deal, and won and lost stages never do.

Only a change of stage or pipeline restarts the count. Editing the deal, commenting on it or
reordering its card does not.

A daily job, at 08:00 server time (UTC by default), emails the people assigned to a deal when it
becomes stalled, or the org's admins when nobody is assigned. A deal is emailed about once in each
stage, not every day. The job skips sample deals and any org nobody has used in the last 30 days.

## Who sees what

| | Admin | Creator | Assignee | Anyone else |
| --- | --- | --- | --- | --- |
| Open, edit, move and comment on a deal, and change its line items | Yes | Yes | Yes | No |
| Delete a deal | Yes | Yes | No | No |

The same rule decides what the list, the board, the totals and the export contain. Being in a team
that is on the deal does not give access to it: assign the person instead.

A deal you may not open answers `404`, exactly as an id that does not exist does, so ids cannot be
probed. An assignee who tries to delete a deal gets `403`, since they can already see it. Deleting
is permanent.

Changing pipelines and stages is for admins only. Every member can read them, since the board and
the deal forms need them.

## When Pipeline is off

Pipeline and Goals leave the menus, their API routes answer as they do for any off module, and the
stalled-deal emails stop. Converting a lead still works but creates no deal. Nothing is deleted:
switching Pipeline back on brings every deal back as it was. A deal that was already stalled by then
is not emailed about.
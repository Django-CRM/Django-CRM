# Reports

A report takes one of your lists, groups its records, and counts them or adds up one of their
amounts: deals by stage, invoices due each month, tickets by person. You can save it, share it with
your organization and download it as a CSV file. Reports are in the menu for everyone, on the web
and in the phone app.

The API is in [Reports](../api/reports.md).

## Making one

Open **Reports** and choose **New report**. Until you have one, the page also offers a few ready-made
reports to start from, on the lists your organization uses.

| Choice | What it does |
| --- | --- |
| **List** | Leads, contacts, accounts, deals, tickets or invoices. A list whose [module](../api/modules.md) is off is not offered. |
| **Show as** | A table, a bar chart, or a single number |
| **Group by**, **Then by** | One or two things to group by, such as person, stage, source, tag or month. A single number has no groups. |
| **Work out** | Count the records, or take the total or average of an amount. Contacts and tickets have no amount, so they are counted. |
| Filters | The list's own filters. They work as they do on the list. |

The figures below change with every choice, before anything is saved. Give the report a name and
choose **Save report**.

From a list, **Make a report** in the **More** menu on the web starts a report with the filters
already on that list.

A report stays on its list. To report on another list, make a new report.

## Whose records it counts

A report counts what the list shows **the person looking at it**. An admin sees the whole
organization's figures, and a member sees figures for the records they can see. Sharing a report
therefore never shows anybody a record, or a total, they could not already see.

Two lists hide some of their records until asked, and a new report starts the same way:

- **Tickets** start with open tickets. Choose **Everything** to count closed ones too, or remove
  the status filter on the phone.
- **Contacts** start with active contacts. Choose **Including inactive** to count all of
  them, or remove the filter on the phone.

**Converted leads are left out unless you tick Include converted leads.** The leads list hides a lead
once it becomes a customer. Tick the box when the question is where your customers came from, since
leaving out the leads that worked would make a good source look like a poor one. The ready-made
**Leads by source** has it ticked.

## Reading the figures

- **Currencies are never added together.** A total or average has a line, or a chart, for each
  currency.
- **A record can count twice across rows.** With two people on one deal, grouping by person counts it
  under both, and the same goes for tags. The rows can then add up to more than the total, and the
  total counts each record once. The page says so when it applies.
- **Records with no amount** are left out of a total or an average, and the page says how many.
- **At most 500 rows are shown.** The CSV has all of them.

## Sharing, changing and deleting

A report is private until you tick **Share with everyone in the organization**. Nobody else can open
a private report, admins included.

| | Its owner | An admin | Anyone else |
| --- | --- | --- | --- |
| Open a private report | Yes | No | No |
| Open a shared report | Yes | Yes | Yes |
| Change it | Yes | No | No |
| Delete a shared report | Yes | Yes | No |

Deleting a report never touches the records it counts. When somebody leaves the organization, their
private reports go and their shared ones stay; from then on only an admin can delete those.

If a list's module is switched off, its reports disappear from the page and come back with it.

A person can keep up to 100 reports.

## Built-in reports

On the web, the page also links to the reports that come with BottleCRM, each shown while its module is on:
forecast, lead outcomes, lead response time and the time report, and for admins, ticket analytics and
receivables.

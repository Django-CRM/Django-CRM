# Estimates and Recurring Invoices

Estimates let you prepare and share proposed costs with customers before creating an invoice. Customers can review an estimate through its public link and accept or decline it. Once accepted, an estimate can be converted into an invoice.

Recurring invoices let you automate invoice generation on a defined schedule. You can configure the billing frequency, customer details, line items, payment terms, and whether generated invoices should be sent automatically.

Both features are part of the **Invoices** module. An organization admin can enable or disable this module through [Modules](../getting-started/modules.md).

## Estimates

Estimates are used to communicate proposed charges to a customer before billing.

### Creating an estimate

Open **Invoices → Estimates** and create a new estimate.

An estimate can include:

- A customer account and contact.
- An optional opportunity.
- Client details, including name and email.
- One or more line items with quantities and unit prices.
- Line-level and document-level discounts.
- Tax and currency information.
- Issue and expiry dates.
- Notes and terms and conditions.

The estimate total is calculated from its line items, discounts, and applicable taxes.

### Sending an estimate

After preparing an estimate, choose **Send**. The client email on the estimate gets a message with the estimate's public link. Without a client email the estimate is still marked Sent, and no message goes out.

If your organization has [approval rules](estimate-approvals.md), an estimate they cover shows **Ask for approval** in place of Send until it is approved. It cannot be turned into an invoice while it waits either.

The customer opens the estimate through its public link. The estimate can move through the Sent and Viewed statuses as the customer interacts with it.

### Customer-facing estimate

Customers can open the public estimate link to review the proposed charges and relevant document details.

When the estimate is available for a response, the customer can:

- **Accept** the estimate.
- **Decline** the estimate.

To accept, the customer enters their name, confirms their email and signs. To confirm the email, they ask for a 6-digit code, which goes to the client email on the estimate, or to its contact's email when that is empty, and enter it on the page. The code works for 10 minutes and for that estimate only. They can draw a signature with a finger or a mouse, or use their typed name instead. The page then shows the signature, and the PDF becomes their signed copy.

When a customer accepts or declines an estimate, the response is recorded against the estimate. The estimates list, on the web and the phone, shows who signed and when, with a link to the signed PDF.

Both sides then get the signed copy by email: the customer, and the estimate's creator and assignees (or the organization's admins when there are none). Its last page is a signing record: the name, the email and whether it was confirmed, the time, the IP address and the browser. The PDF your team downloads has that page too. The PDF on the customer's link does not, because anyone holding the link can open it.

If somebody on your team edits a sent estimate while the customer has it open, the customer is shown the new text and has to read it again before accepting.

An admin can turn the code off under **Settings → Organization → Edit**, in "Estimate signing". The customer then types any email address, and the signing record says it was not confirmed. An estimate with no email address at all is accepted that way too.

This is a simple electronic signature. It does not prove the signer's identity the way a certified e-signature service does.

Once a customer has accepted an estimate, it cannot be deleted, and its wording, client details and dates can no longer be changed, so the signed copy always matches what they agreed to. Its amounts are already fixed once it is sent.

Estimates accepted before signatures were added show "Accepted by" instead of "Signed by".

An expired estimate cannot be accepted. Only sent estimates expire; a draft stays a draft. Giving an expired one a later expiry date
puts it back to the status it had. Estimates that are not in an eligible status cannot be accepted or declined through the public actions.

### What happens after acceptance?

Accepting an estimate can trigger additional actions depending on its configuration:

- **Project creation:** If the estimate is configured to start a project on acceptance, the system can create the project using the estimate's relevant details.
- **Deposit invoice:** If a deposit percentage is configured, the system can create a draft deposit invoice.
- **Notifications:** Relevant organization members are notified about the acceptance.

These actions are optional and depend on the estimate configuration.

### Converting an estimate into an invoice

An estimate can be converted into an invoice through the conversion action. The conversion process marks the estimate as Accepted and creates a draft invoice. An estimate that is Declined or Expired keeps that status (from django-crm 1.78.4).

The resulting invoice is created as a draft and carries over the relevant customer, document, and line-item information from the estimate. The invoice can then be reviewed and managed through the normal invoice workflow.

For proposal-specific functionality, see the [Proposals documentation](proposals.md).

## Recurring Invoices

Recurring invoices are templates that automatically generate invoices according to a configured schedule.

Open **Invoices → Recurring** to manage recurring invoice schedules.

### Creating a recurring invoice

A recurring invoice schedule can contain:

- A title and customer details.
- An optional account, contact, and opportunity.
- One or more recurring line items.
- Currency, payment terms, discounts, and tax settings.
- Notes and terms and conditions.
- Assigned members and teams.
- A start date and optional end date.
- A recurrence frequency.
- An auto-send setting.

The schedule maintains a next generation date and an invoice generation count.

### Recurrence frequencies

The following frequencies are available:

| Frequency | Description |
| --- | --- |
| `WEEKLY` | Generate every week |
| `BIWEEKLY` | Generate every two weeks |
| `MONTHLY` | Generate every month |
| `QUARTERLY` | Generate every three months |
| `SEMI_ANNUALLY` | Generate every six months |
| `YEARLY` | Generate every year |
| `CUSTOM` | Generate using a custom day interval |

For custom recurrence, configure the number of days between generations.

### Automatic invoice generation

The recurring invoice generation task is designed to run daily. It checks active schedules whose next generation date is due.

For each eligible schedule, the system creates an invoice using the schedule's customer, financial, and line-item details.

Generated invoice status depends on the auto-send setting:

- **Auto-send disabled:** The generated invoice starts as `Draft`.
- **Auto-send enabled:** The generated invoice starts as `Sent`, provided the schedule contains line items.

Each one is emailed to the schedule's client email, or to its contact's email when none is set. If auto-send is enabled but the schedule has no line items, or there is no email address to send to, the system creates a draft invoice instead.

After generation, the schedule's next generation date advances and its invoice generation count increases.

Generation uses the organization's local date and protects against duplicate generation when scheduled task runs overlap.

### Pausing and resuming a schedule

Recurring schedules can be paused and resumed without deleting the schedule.

Use the toggle action on the recurring invoice to change its active state.

- **Active:** The schedule is eligible for automatic invoice generation when its next generation date is due.
- **Inactive:** The schedule is excluded from automatic generation.

The recurring invoice schedule and its configuration remain available when paused.

### End date behavior

A recurring invoice can have an optional end date.

The schedule remains eligible for generation on its end date. Once the end date is earlier than the current organization-local date, the generation task deactivates the schedule.

Schedules without an end date do not automatically stop because of an end-date condition.

## Access and Permissions

Object-level permissions apply to invoices, estimates, and recurring invoices.

- **Organization admins:** Can view and manage all relevant records within their organization.
- **[Managers](managers.md):** Can also view and edit the records of the people in their teams, but not delete them.
- **Other organization members:** Can access records they created or records assigned to them.
- **Organization isolation:** Records belonging to another organization are not accessible.
- **Restricted records:** Records a user is not permitted to access are returned as not found rather than exposing their existence.

Customer-facing estimate links provide access to the public estimate workflow. They do not grant access to the organization's internal invoice management features.

For the broader invoice workflow, see [Invoices](invoices.md).

## Related Documentation

- [Invoices](invoices.md)
- [Proposals](proposals.md)
- [Modules](../getting-started/modules.md)

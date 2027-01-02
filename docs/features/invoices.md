# Invoices

Invoices track what customers owe, from draft bills and estimates through sending, partial or full
payments, overdue reminders, and PDF/CSV export. You can create invoices directly, convert an
accepted estimate, or generate one from a won opportunity or unbilled project time entries.

Invoices are a module, **Invoices**, on for every org by default; an admin can switch it off in
[Modules](../getting-started/modules.md). The backend lives in `backend/invoices/` and the web UI
under `frontend/src/routes/(app)/invoices/` (including `estimates/`, `recurring/`, `products/`,
`templates/`, `reports/`, `new/`, and `[id]/`).

## What an invoice holds

| Field / Area | Notes |
| --- | --- |
| `account` / `contact` | The billed client account and the person it goes to, both required. **New account** and **New contact** under the pickers add one without leaving the form, here and on estimates and repeating invoices |
| `opportunity` / `project` | Optional links when created from a won deal or project time entries |
| `status` | `Draft`, `Sent`, `Viewed`, `Paid`, `Partially_Paid`, `Overdue`, `Pending`, `Cancelled` |
| `payment_terms` | `DUE_ON_RECEIPT`, `NET_15`, `NET_30`, `NET_45`, `NET_60`, `CUSTOM` |
| `line_items` | Quantity, unit price, optional line discount (`PERCENTAGE` or `FIXED`), and net amount |
| Document totals | Subtotal (sum of line net amounts), document discount, `tax_rate` (0–100%), and `shipping_amount` (>= 0) |
| `payments` | Recorded payments (`CASH`, `CHECK`, `CREDIT_CARD`, `BANK_TRANSFER`, `PAYPAL`, `STRIPE`, `OTHER`) |
| `assigned_to` | Org members assigned to the invoice |
| `comments` / `attachments` | Internal notes and file attachments on the invoice |

## Lifecycle and statuses

- **Draft / Pending:** New invoices start before billing; `Draft` and `Pending` are excluded from
  unpaid receivables.
- **Sent / Viewed:** Sending an invoice delivers it to the customer and makes its public link
  available.
- **Partially Paid / Paid:** Recording payments updates the paid balance; `mark-paid` settles the
  invoice as `Paid`.
- **Overdue:** A daily job (`check_overdue_invoices`) moves past-due unpaid invoices (`Sent`, `Viewed`,
  `Partially_Paid`) to `Overdue`. Receivables totals and aging reports share `UNPAID_STATUSES`
  (`Sent`, `Viewed`, `Partially_Paid`, `Overdue`). Giving an overdue invoice a later due date moves it
  back to the status it had.
- **Cancelled:** Cancels an invoice without deleting its history.

Common actions on an invoice include **Send** (`POST /api/invoices/<id>/send/`), **Mark Paid**
(`POST /api/invoices/<id>/mark-paid/`), **Duplicate** (`POST /api/invoices/<id>/duplicate/`),
**Cancel** (`POST /api/invoices/<id>/cancel/`), **PDF** (`GET /api/invoices/<id>/pdf/`), and
**CSV Export** (`GET /api/invoices/export/`).

**Send** emails the invoice to its contact. If the contact has no email address, add one first:
the invoice stays as it is until there is somebody to send it to.

## Payment reminders

An unpaid invoice you have sent can remind the customer by email. Set it under **Payment reminders**
on the new invoice form, or change it later with **Change reminders** on the invoice, on the web and
on the phone:

- **On or off.** On for a new invoice.
- **Days before due** and **days after due.** 3 and 7 to start with, at most 365. 0 sends none on
  that side.
- **How often.** **Once** sends one email on each side of the due date. **Every week until paid**
  repeats it every 7 days.

Reminders go to the same address as the invoice: its contact's, unless the invoice has its own client
email. They stop when the invoice is paid or cancelled. A single reminder after the due date that is more than
a week late is not sent, so switching the job on does not write to every old customer. A daily job sends them, so a self-hosted server
needs [Celery beat](../self-hosting/email-and-celery.md) or the
[`run_daily_invoice_jobs`](../reference/management-commands.md#run_daily_invoice_jobs) command.

## Related areas

- **Estimates** (`/invoices/estimates/`): Draft and send quotes, export PDFs, and convert an
  estimate into an invoice (`/api/invoices/estimates/<id>/convert/`). Rules can ask for a second
  person's yes first: [Estimate approvals](estimate-approvals.md).
- **Recurring invoices** (`/invoices/recurring/`): Schedule `WEEKLY`, `BIWEEKLY`, `MONTHLY`,
  `QUARTERLY`, `SEMI_ANNUALLY`, `YEARLY`, or `CUSTOM` billing and pause or resume it via
  `/api/invoices/recurring/<id>/toggle/`.
- **Estimates and Recurring Invoices guide**: See the [detailed guide](estimates-and-recurring-invoices.md) for estimate workflows, customer acceptance, invoice conversion, and recurring invoice schedules.
- **Products** (`/invoices/products/`): Reusable catalog items for line items.
- **Templates** (`/invoices/templates/`): Reusable invoice layouts and editor settings. A template's own
  HTML and its CSS may each be up to 200,000 characters. Its PDF is made in a separate process with
  15 seconds and 1 GB of memory; one that needs more is refused with `503` until the template is edited,
  or for 10 minutes. Each server worker makes one such PDF at a time.
- **What reports count:** billed and owed figures leave out drafts, pending and cancelled invoices.
  Money collected is every payment, part payments included, on its `payment_date`.
- **Reports & Statements** (`/invoices/reports/`): Dashboard summary, revenue report, accounts
  receivable aging report, and per-account statements (including PDF).

## Who sees what

Object-level access in `backend/invoices/permissions.py` applies to invoices, estimates, and
recurring invoices:

- **Org admins** see and act on every record in their organization.
- **Other org members** see and act only on records they created (`created_by`) or are assigned to
  (`assigned_to`).
- A **[manager](managers.md)** also sees and acts on the records of the people in their teams, but
  does not delete them.
- Records a caller may not open, and records from another organization, answer `404` (`Invoice not found` /
  `Estimate not found` / `Recurring invoice not found`), matching missing IDs.
- **Reports and account statements** (`/api/invoices/reports/*`, `/api/invoices/statements/*`) are
  admin-only.

## When Invoices is switched off

When an admin switches **Invoices** off in [Modules](../getting-started/modules.md):

- **Nothing is deleted.** Existing invoices, estimates, recurring schedules, products, and
  templates stay in the database and return in the same state if switched back on.
- **Hidden across the app:** Invoices leave the navigation menus, search, and Today, and invoice
  API routes respond as if they do not exist.
- **Customer-facing links and reminders stop:** Public invoice links stop opening, the customer
  portal hides invoices, and scheduled reminders/emails stop.
- **Account deletion guard remains:** Accounts with existing invoices, estimates, or recurring
  invoices still cannot be deleted while the module is off.

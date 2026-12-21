# Invoices

An invoice bills an account for work done, with line items, tax, shipping
and a due date. The same module holds the documents that lead up to and
follow from an invoice: estimates (quotes the customer accepts before any
money is due), recurring invoices (a schedule that drafts invoices on its
own), products, invoice templates, payments and reports. An admin can
switch the Invoices module off in
[Modules](../getting-started/modules.md), which stops recurring invoices
and payment reminders and takes already-sent customer links down with it.

The code is `Invoice`, `Estimate`, `RecurringInvoice`, `Product` and
`InvoiceTemplate` in `backend/invoices/models.py`, the views in
`backend/invoices/api_views.py`, and the pages under
`frontend/src/routes/(app)/invoices/` (including `estimates/`,
`recurring/`, `products/`, `templates/` and `reports/`). The API reference
is [Invoices (API)](../api/invoices.md).

## The record

| Field | Notes |
| --- | --- |
| `invoice_number`, `invoice_title` | The number is unique per org. |
| `status` | `Draft` (the default), `Sent`, `Viewed`, `Paid`, `Partially_Paid`, `Overdue`, `Pending`, `Cancelled`. |
| `account`, `contact` | Mandatory in practice: the account is the legal entity responsible for payment and the contact is the "Bill To" person. The serializer enforces both. |
| `opportunity`, `project` | Optional links, for ROI and commission tracking and for project billing. |
| `subtotal`, `discount_*`, `tax_rate`, `tax_amount`, `shipping_amount`, `total_amount` | The money. `tax_rate` and `shipping_amount` are validated. |
| `currency` | The invoice's currency, `USD` by default. |
| `amount_paid`, `amount_due` | Payment tracking, fed by payments. |
| `issue_date`, `due_date`, `payment_terms` | Terms are `DUE_ON_RECEIPT`, `NET_15`, `NET_30` (the default), `NET_45`, `NET_60` or `CUSTOM`. |
| `sent_at` | Set when the invoice is sent. |

Client name, email, phone and the billing and client addresses are stored
as flat fields on the invoice, denormalized so a PDF and a history stay
correct even if the contact changes later.

## How it moves

An invoice starts as a `Draft`. Sending it (`POST /api/invoices/<id>/send/`)
moves a draft to `Sent` and records `sent_at`; a `Paid` or `Cancelled`
invoice cannot be sent. Payments then move it toward `Paid`, or leave it
`Partially_Paid`. Cancelling (`POST /api/invoices/<id>/cancel/`) is
refused for an already cancelled or paid invoice. A PDF is rendered on
demand (`/api/invoices/<id>/pdf/`), and an issued invoice's documents are
locked against edits.

Estimates follow `Draft`, `Sent`, `Viewed`, `Accepted`, `Declined` or
`Expired`. An accepted estimate can be converted into an invoice
(`POST /api/invoices/estimates/<id>/convert/`).

A recurring invoice is a template with a frequency (`WEEKLY`, `BIWEEKLY`,
`MONTHLY`, `QUARTERLY`, `SEMI_ANNUALLY`, `YEARLY` or `CUSTOM`, with
`custom_days` for the last), a start date and a `next_generation_date`.
When its next date falls due, a draft invoice is generated for it, sent
automatically only when `auto_send` is on. Missed dates are caught up by
the `advance_missed_recurring_invoices` management command (see
[Management commands](../reference/management-commands.md)). A recurring
invoice can be paused instead of deleted.

## Who sees what

Invoice and estimate access is centralized in `backend/invoices/permissions.py`
(`has_object_access`): org admins, the user who created the record, and
profiles it is assigned to. A record outside the caller's org, or one the
caller may not open, answers `404` with the same body either way, so
checking ids cannot tell the two apart.

## The API

All routes are under `/api/invoices/`.

| Route | What it does |
| --- | --- |
| `GET` / `POST /api/invoices/` | List or create invoices. |
| `GET` / `PUT` / `DELETE /api/invoices/<id>/` | One invoice. |
| `POST /api/invoices/<id>/send/` | Send a draft. |
| `POST /api/invoices/<id>/mark-paid/` | Mark an invoice paid. |
| `POST /api/invoices/<id>/cancel/` | Cancel an invoice. |
| `POST /api/invoices/<id>/duplicate/` | Copy an invoice. |
| `GET /api/invoices/<id>/pdf/` | Render the invoice as a PDF. |
| `GET` / `POST /api/invoices/estimates/` | List or create estimates. |
| `POST /api/invoices/estimates/<id>/send/` | Send an estimate. |
| `POST /api/invoices/estimates/<id>/convert/` | Convert an estimate into an invoice. |
| `GET` / `POST /api/invoices/recurring/` | List or create recurring invoices. |
| `POST /api/invoices/recurring/<id>/pause/` | Pause a recurring invoice. |
| `GET` / `POST /api/invoices/products/` | List or create products. |
| `GET` / `POST /api/invoices/templates/` | List or create invoice templates. |

## Modules

| Route | Needs |
| --- | --- |
| `/api/invoices/...` (including estimates, recurring invoices, products and templates) | Invoices |
| Public invoice and estimate links (`/api/public/invoices/`) | Invoices |

While Invoices is switched off its routes answer as every off module does
([Modules (API)](../api/modules.md#what-an-off-module-answers)). Recurring
invoices that fall due while it is off are not sent later, and payment
reminders that fall due while it is off are not sent later.

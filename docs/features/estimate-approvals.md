# Estimate approvals

An admin can ask for a second person's yes before an estimate goes to the client: when the discount
is large, when the total is large, or always. Without a rule, estimates are sent as before.

The rules live under **Settings → Estimate approvals** (`/settings/estimate-approvals`) and the
requests under **Invoices → Approvals** (`/invoices/approvals`). The phone app has both.

## Rules

| Setting | What it does |
| --- | --- |
| Discount of at least | A percentage off the list price, counting line discounts and the discount on the whole estimate together |
| Total of at least | An amount in one currency. An estimate in another currency is not compared, so make one rule per currency |
| Approved by | Any admin, or a [manager](managers.md) of the team the estimate belongs to |
| Named people | Anyone picked here can approve as well |

With both a discount and a total, an estimate must meet both. With neither, every estimate needs
approval. When several rules cover an estimate, each needs its own approval.

Only admins change rules; everybody can read them. A rule that has been used is turned off when
deleted, so past approvals keep its name.

## Asking and deciding

1. The estimates list shows **Ask for approval** in place of Send. The note is optional.
2. Everybody who can approve is notified and emailed.
3. They see the total, the discount and the note, and approve or reject with a reason. An approver
   does not need access to the estimate itself.
4. The person who asked is notified and emailed. Once approved, **Send** is back. After a rejection
   the reason shows on the estimate, and they can change it and ask again.

An approval is for the prices it was given on. Changing the client, the currency, a line, a discount
or the tax means asking again; changing the title or the notes does not.

Nobody can approve their own request, admins included. Someone who is the only possible approver is
told so when they ask: name another person on the rule, or turn it off.

An estimate waiting for approval cannot be turned into an invoice either. Once the client has it,
the rules no longer apply to it.

## What it does not cover

- The rule holds the Send button. A draft's PDF can still be downloaded and passed on by hand.
- Invoices written without an estimate are not checked.
- There is no order between approvers, and no way to hand approvals to someone else while away.

## For developers

`standing()` in `backend/invoices/approvals.py` works out where an estimate stands, and `refusal()`
is what the send and convert views ask. The endpoints are in the
[API reference](../api/invoices.md#estimate-approvals).

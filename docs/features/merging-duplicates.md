# Merging duplicates

Leads, contacts and accounts can be checked for possible duplicates and merged, on both the web and
phone apps. When you merge two records, one stays (the **keeper**) and the other is merged into it
and deleted (the **loser**).

For merging tickets, see [Tickets](tickets.md#merging-and-unmerging).

The shared logic lives in `backend/common/duplicate_detection.py` and the shared API views are in
`backend/common/views/duplicate_views.py`. Each module configures its own rules in
`backend/leads/views/duplicate_views.py`, `backend/contacts/duplicate_views.py` and
`backend/accounts/duplicate_views.py`.

## Merging two records

1. Open the lead, contact or account. If it looks like another one, a duplicates panel lists the
   matches.
2. Compare the two side by side and pick the one to keep.
3. Confirm. Tasks, comments, files and everything else linked to the other record move to the one you
   kept, its blanks are filled in, and the other record is deleted. This cannot be undone.

You can only keep a record if you may delete the other one. The rest of this page is the detail.

## How possible duplicates are found

The app checks for duplicates in two places:

- **While creating a record**: as you type into a create form, the app calls
  `POST /api/<module>/duplicates/` with the fields entered so far (rate-limited to 120 requests per
  minute per user).
- **On a saved record's detail page**: the duplicates panel calls
  `GET /api/<module>/<id>/duplicates/` to list active matches in the same org.

Up to 10 active matches are returned, newest first. Only records you are allowed to read are
checked, so a record you cannot open never appears in the results and is never counted.

| Field | Matching rule | Applies to |
| --- | --- | --- |
| `email` | Case-insensitive exact match | Leads, contacts, accounts |
| `phone` | Last 10 digits (or all digits for 7 to 9 digit numbers), ignoring separators. For leads and contacts, also checks the normalized E.164 number using the org's default country | Leads, contacts, accounts |
| `first_name` + `last_name` | Both first and last name must match, case-insensitively | Leads, contacts |
| `company_name` | Exact case-insensitive match, only when no person name is entered | Leads |
| `name` | Matches after ignoring case, punctuation, a leading "The" and trailing legal suffixes (such as `Inc`, `Ltd`, `LLC`, `Corp`, `GmbH`, `Pvt`, `SA`) | Accounts |
| `website` | Same host name, ignoring scheme, `www.` prefix and path | Accounts |

Converted leads are excluded from duplicate results and cannot be merged.

## Comparing records and choosing what to keep

Each match displays list-level fields (`id`, display name, email, phone), which rules matched
(`matched_on`), and whether you are allowed to delete that record (`can_delete`).

When you merge, you pick which record stays as the keeper and which record is merged away via
`POST /api/<module>/<keeper_id>/merge/` with `{"merge_id": "<loser_id>"}`. You do not pick
individual fields one by one; instead, the keeper keeps its existing values and only fills in its
blanks from the loser:

- **Plain fields**: copied from the loser only if the keeper's field is blank.
- **Grouped fields**: copied as a complete unit only if the keeper holds none of them:
  - Address (`address_line`, `city`, `state`, `postcode`, `country`)
  - Name (`salutation`, `first_name`, `last_name`)
  - Source (`source`, `source_detail`, `source_ref`, `campaign_tags`)
  - External reference (`external_source`, `external_id`)
- **Money fields**: `opportunity_amount` and `annual_revenue` are copied only if the keeper has no
  amount and its currency is blank or matches the loser's. A currency is never copied on its own.
- **Custom fields**: filled key by key wherever the keeper's value is blank.
- **Do not call**: if either record has `do_not_call` set, the merged record keeps it set.
- **Marketing consent**: handled together as a group using `common.marketing_consent.take_over`.
- **Owners (`assigned_to`, `teams`)**: treated like scalar fields. The keeper's owners stay, and
  the loser's are taken only if the keeper has none.
- **Never copied**: identity, org, audit timestamps, workflow position (`status`, `stage`,
  `kanban_order`, `won_at`, `lost_at`), and `waiting_reminded_at`.

## What moves and what happens to the other record

Inside a single locked database transaction, the merge moves everything pointing to the loser onto
the keeper:

- **Related records**: every foreign key and many-to-many relation pointing to the record (such as
  tasks, deals, cases, invoices, interactions, tags and linked contacts) is repointed to the
  keeper. Duplicate links the keeper already has are skipped.
- **Generic relations and activity**: comments, attachments and activity entries move to the
  keeper.
- **Lead response metrics**: for leads, response fields are refreshed after the loser's interactions
  move over.

After links move, the **loser is permanently deleted**, and the keeper is saved with its filled
blanks. One exception is `PortalLoginToken` on a contact: it stays with the loser and is deleted
with it so an old sign-in code cannot be reused on the keeper's portal.

Automation rules are suppressed during the merge, and the merge is recorded in the audit log once
the transaction commits.

## Can a merge be undone?

No. Unlike tickets, merging leads, contacts or accounts permanently deletes the loser record and
cannot be undone.

## Who can merge

To merge two records:

1. You must be able to **read both** records (in your org). If either record does not exist or is
   hidden from you, the API returns `404`.
2. You must have **delete permission** on the loser record, because merging deletes it. If you can
   read both records but cannot delete the loser, the API returns `403`.
3. Neither record can be a **converted lead**. Converted leads are refused with `400`.
4. A record cannot be merged into itself (`400`).

Delete permissions are defined by each module's `access.py` (`may_delete_lead`, `may_delete_contact`
and `may_delete_account`).

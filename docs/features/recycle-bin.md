# Recycle bin

A deleted lead, contact, account, deal, ticket or task goes to the recycle bin for 30 days and can
be put back from there. It is under **Settings, Recycle bin**, on the web and in the phone app.

## Who sees what

- An **org admin** sees everything that was deleted, may restore any of it, and may delete it for
  good early.
- A **member** sees and restores what they deleted themselves. They cannot delete it for good, so
  an admin can always undo a delete.
- Records of a module that is switched off are not shown until it is on again.

## What comes back

Everything that went with the record: its notes, files, tags, assignees, calls and change history,
and the links other records had to it. An account brings back the deals and tickets that were
deleted with it, and a task the subtasks. The record keeps its id, so old links to it work again.

A member who deletes an account they created is refused when it has tickets or deals somebody else
created, since those would go with it. An admin can delete it.

Restoring sends no email and sets off no automation rule. Connected apps get the record's `created`
webhook, since they were told it was deleted.

A restore is refused, with the reason, when:

- another lead or contact now has the same email address, or another account the same name;
- what the record cannot exist without is gone.

If something it was only linked to is gone, such as a tag, it is restored without that link and you
are told. When both an account and one of its records were deleted separately, restore the account
first.

## What does not go to the bin

These are still deleted at once: a record merged into another, an
[erased person](../api/personal-data.md#erase), sample data, and every other kind of record
(estimates, products, documents, projects, articles and custom object records). Invoices are cancelled, not
deleted.

Erasing a person also removes what the bin holds about them.

## After 30 days

The record can no longer be restored, and it is removed with its notes and files. The daily job
`common.tasks.purge_recycle_bin` does that where Celery beat runs. Without beat, each delete in the
organization also clears up to 20 records whose time is over.

## API

| Endpoint | Methods |
| --- | --- |
| `/api/recycle-bin/` | GET, with `limit` (at most 100) and `offset` |
| `/api/recycle-bin/{id}/restore/` | POST |
| `/api/recycle-bin/{id}/` | DELETE, for good, admins only |

`{id}` is the entry's id, not the record's. A restore answers with the record:

```json
{"object_key": "deal", "record_id": "…", "links_lost": false}
```

A refused restore is a `409` with the reason in `errors`. An entry that is not yours, has expired or
was already restored is a `404`. These need a signed-in session: personal access tokens and the org
API key are refused.

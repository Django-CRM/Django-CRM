# Documents

A document is one file kept in the CRM with a title and the list of people and teams who may open
it: a contract, a runbook, a price sheet. It is not an attachment on another record. It stands on
its own, and you share it directly with the people who need it.

Documents are a module, **Documents**, on for every org by default; an admin can switch it off in
[Modules](../getting-started/modules.md). The model is `Document` in
`backend/common/models.py`, the API is `backend/common/views/document_views.py`, and the screens
are `frontend/src/routes/(app)/documents/` and `mobile/lib/screens/documents/`.

## The record

| Field | Notes |
| --- | --- |
| `title` | Required when you upload. Unique in the org, ignoring case: a second one is `400` "Document with this Title already exists" |
| `document_file` | One file per document, required when you upload, at most 25 MB ([Uploading](#uploading)). Stored under `docs/<timestamp>/<filename>` by `document_path` |
| `status` | `active` (default) or `inactive`, the archive ([Archiving and restoring](#archiving-and-restoring)) |
| `shared_to` | The people it is shared with. May be empty |
| `teams` | The teams it is shared with. May be empty |
| `org`, `created_by` | Server-derived: the caller's org and user, never read from the body |
| `created_at` | When it was uploaded; the web and phone lists sort newest first |

The API row also carries `size_bytes`, the stored file's size, which is `null` when the server
cannot read it (a missing file must not fail the whole list), and each team share with the team's
current `member_count`.

### Who sees what

Every document belongs to one org, and every query is scoped to it: another org's id answers
`404` exactly like an id that does not exist.

Admins see every document in the org. An admin is a member with role `ADMIN`, or a Django
superuser (`is_org_admin` in `backend/common/permissions.py`). Everyone else sees a document only
when one of these is true:

- they uploaded it (`created_by` is their user);
- it is shared with them (`shared_to` holds their profile);
- it is shared with a team they belong to (`teams` holds one of their teams).

`_visible_to` in `document_views.py` is the single definition, used by the list and by every
object check through `may_read_document`. An upload shared with nobody is visible only to its
uploader and to admins.

Reading is broader than changing. Renaming, re-sharing, archiving, replacing the file and deleting
are limited to the uploader and admins (`_may_write` and `_may_delete`, which are the same rule).
Someone a document is merely shared with can open and download it, but the API answers `403`
"You do not have Permission to perform this action" to any change, and the manage page says
"Owner or admin only" instead of drawing a form that would be refused.

Sharing with a team reaches whoever is in the team now, not a snapshot of it: the check is against
the teams you belong to, and the share shows the team's current member count, as "Support (3)".

## Uploading

Any member of the org can upload, not only admins: `DocumentListView.post` checks that the caller
is signed in and has an org context, and nothing more. An upload is a title, a file and,
optionally, the people and teams to share it with; `created_by` and `org` come from the session.

The file is capped at 25 MB (`ATTACHMENT_MAX_BYTES` in `backend/common/utils.py`, enforced by
`validate_upload_size` on the serializer's file field). A title already used in the org is
refused whatever the case, so two different files cannot share one name.

## Sharing

The upload form and the manage page list the org's active people and its teams, and a document
can be shared with either list, or both. Saving a change to sharing replaces both lists: whoever
you leave unchecked is removed. A person deactivated since they were given a share has no
checkbox any more, and the manage page keeps their share when you save, saying so as "Also shared
with one person no longer active".

Sharing does not hand over the document itself. It lets the other person open and download it;
only the uploader and admins can change or delete it.

## Archiving and restoring

`status` is `active` or `inactive`, and the second is the archive. Both apps show active documents
by default. On the web, the "Including archived" view (`?archived=1`) adds them, and an explicit
Status filter overrides the default; the phone has a show-archived toggle. Archiving keeps the
file, its shares and its uploader, and is the reversible way to get a document out of the way. Set
the status back to `active` to restore it.

## Replacing the file

The manage page can replace the stored file in place: the record stays, and so do the title, the
uploader and every share. Leaving the file input empty keeps the current file. This is how you
correct a wrong upload, rather than deleting and uploading again, which drops every share.

## Downloading

Opening a document's title in the list downloads the file through
`GET /api/documents/<id>/download/`, which applies `may_read_document` before streaming the
bytes. The web app proxies it at `/api/documents/<id>/download`
(`frontend/src/routes/api/documents/[id]/download/+server.ts`), and the phone app calls the API
directly. Neither app links to the stored file address: it has no per-file authorization, so a
link built from it would be open to other tenants and broken for the person entitled to it. The
downloaded file is named after the document's title (or `document`), not the stored upload path.

## Deleting

Delete is permanent and removes the document for everyone it was shared with. It is limited to
the uploader and admins (`_may_delete`), and both apps put it behind a second confirmation. The
file is no longer reachable through the app. Archive instead when you only want it out of the
list: the archive keeps everything and can be undone.

## The API

All routes are under `/api/documents/` and need a signed-in caller with an org context. Opening a
document you may not, or changing one you do not own, is `403` `{"error": true, "errors": "You do
not have Permission to perform this action"}`, and a missing or other-org document is `404`.

| Route | What it does |
| --- | --- |
| `GET /api/documents/` | The list, split into a `documents_active` and a `documents_inactive` envelope, each with `documents_<status>_count`, `documents_<status>` and `offset`, plus `users` and `status_choices`. Filters: `title` (contains, any case), `status`, `shared_to` (a profile id, or a JSON list of them), `limit` and `offset`. A `limit` above 1000 is clamped (`CappedLimitOffsetPagination`) |
| `POST /api/documents/` | Upload: `title` and `document_file` required, `shared_to` and `teams` optional (ids, or a JSON list of them). `201` `{"error": false, "message": "Document Created Successfully"}` |
| `GET /api/documents/<id>/` | The detail: `doc_obj`, `file_type_code` and `users` |
| `PUT /api/documents/<id>/` | Update the record and the share lists: the two lists in the body replace the stored ones. `200` with a message |
| `PATCH /api/documents/<id>/` | Update the file, title or status. It never touches `shared_to` or `teams` |
| `DELETE /api/documents/<id>/` | Delete it. `200` `{"error": false, "message": "Document deleted Successfully"}` |
| `GET /api/documents/<id>/download/` | The file's bytes, as an attachment |

Because a `PUT` with no share lists clears them, a client that is not changing sharing sends a
`PATCH` instead; both apps do.

## Modules

Every route above needs the **Documents** module (`ROUTE_MODULES` in
`backend/common/modules.py`), downloads included. While it is off:

- Documents leaves every menu, and `/documents` in both apps shows the module page instead of the
  list (`moduleGuard` in `frontend/src/lib/server/v2/modules.ts`, and
  `mobile/lib/routes/module_routes.dart`).
- The API answers `404` `{"detail": "Documents is switched off for this organization.", "code":
  "module_off", "module": "documents"}`, so a download link stops opening too.
- Nothing is deleted. Documents, files and shares stay as they were, and switching Documents back
  on brings them all back unchanged.

The catalogue entry is "Documents and their downloads" in `backend/common/modules.py`.

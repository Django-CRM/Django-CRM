# Documents

A document is one uploaded file kept inside the org, with a title and a
share list. Any member of the org can upload one; who can then open or
download it depends on who uploaded it and who it was shared with. An admin
can switch the Documents module off in [Modules](../getting-started/modules.md),
which takes the pages and the downloads down with it.

The code is `Document` in `backend/common/models.py`, the views in
`backend/common/views/document_views.py`, and the pages under
`frontend/src/routes/(app)/documents/` (`+page.server.ts` for the list,
`new/` for upload, `[id]/edit/` for editing). The module gate is
`"api/documents/": Requires(("documents",))` in `backend/common/modules.py`.

## The record

| Field | Notes |
| --- | --- |
| `title` | Required on upload (`DocumentCreateSerializer` in `backend/common/serializer.py`), and unique per org without regard to case. The download is served under this name. |
| `document_file` | The uploaded file, stored under `docs/<timestamp>/` (`document_path`). Its size is checked by `validate_upload_size`. |
| `status` | `active` (the default) or `inactive`. The list shows active documents first; `?archived=1` or an explicit `?status=` includes inactive ones. |
| `shared_to` | People the document is shared with. |
| `teams` | Teams the document is shared with; every member of such a team can read it. |
| `org`, `created_by` | Set by the server from the caller's session on upload. |

The serializer also reports `size_bytes` (the file's size on disk, or `null`
when it cannot be read) and, for each team, its member count.

## Who sees what

Reading is broad, writing is narrow (`_may_read`, `_may_write` and
`_may_delete` in `DocumentDetailView`):

- **Read** (list, detail and download): org admins, the person who uploaded
  the document, anyone in `shared_to`, and anyone in a team in `teams`.
  `_visible_to` in `backend/common/views/document_views.py` is the single
  definition the list and the detail view both use.
- **Edit or delete**: only the uploader or an org admin. A share is a copy
  to read, not permission to rewrite the original or remove it for
  everyone else, so a person merely shared with a document gets `403` on
  edit and delete.
- A document from another org answers `404`, the same as an id that does
  not exist.

Uploading itself is not gated by role: any signed-in member of the org can
add a document. Only authentication and org context are checked
(`DocumentListView.post`).

## How it moves

Upload (`POST /api/documents/`, `201`) creates the document, then adds the
`shared_to` people who are active members of the org and the named teams.
Editing has two shapes: `PUT` replaces the share lists outright (a person
already shared with stays shared even if deactivated since), while `PATCH`
only applies the fields sent, leaving shares alone. Archiving is just
setting `status` to `inactive`; the file and shares stay in place.
Deleting (`DELETE /api/documents/<id>/`) removes the record.

Downloads never use a media URL. `GET /api/documents/<id>/download/`
(`DocumentDownloadView`) streams the file as an attachment named after the
title, gated by the same read check as the detail view.

## The API

All routes are under `/api/documents/`. Errors use
`{"error": true, "errors": ...}`.

| Route | What it does |
| --- | --- |
| `GET /api/documents/` | The list, as two separately paginated envelopes, `documents_active` and `documents_inactive`, plus `users` and `status_choices`. Filters: `title` (substring), `status`, and `shared_to` (a JSON array of profile ids). |
| `POST /api/documents/` | Upload; `201` `{"error": false, "message": "Document Created Successfully"}`. |
| `GET /api/documents/<id>/` | One document, with `file_type_code` and the org's people. |
| `PUT /api/documents/<id>/` | Full edit, including replacing `shared_to` and `teams`. |
| `PATCH /api/documents/<id>/` | Partial edit. |
| `DELETE /api/documents/<id>/` | Delete; `200` `{"error": false, "message": "Document deleted Successfully"}`. |
| `GET /api/documents/<id>/download/` | Stream the file as an attachment. |

## Modules

| Route | Needs |
| --- | --- |
| `/api/documents/...` (including downloads) | Documents |

While Documents is switched off, its routes answer as every off module
does ([Modules (API)](../api/modules.md#what-an-off-module-answers)).

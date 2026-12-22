# Documents

Documents is BottleCRM's shared file library for the files a team sends and reuses often:
contracts, runbooks, price sheets and templates. Anyone in the organization can upload a file
and choose which people or teams can open it. Downloads go through an authenticated endpoint
gated by the same read rules as the record itself rather than a direct `/media/` link.

Documents is a module, **Documents** (`key="documents"`, group `serve` in
`backend/common/modules.py`), on for every org by default; an admin can switch it off in
[Modules](../getting-started/modules.md). The backend lives in `Document`
(`backend/common/models.py`), `DocumentSerializer` and `DocumentCreateSerializer`
(`backend/common/serializer.py`), and `backend/common/views/document_views.py`. The web app
routes live in `frontend/src/routes/(app)/documents/` with their server client in
`frontend/src/lib/server/v2/documents.ts`.

## What a document holds

Each row in the `document` table (`Document` in `backend/common/models.py`) stores:

| Field | Notes |
| --- | --- |
| `title` | Required on create and edit (`DocumentCreateSerializer`); must be unique within the org, case-insensitively (`title__iexact`). Also used as the downloaded filename (`DocumentDownloadView.get`). |
| `document_file` | Required on create (`FileField`, `max_length=5000`). Stored under `docs/<unix_timestamp>/<filename>` (`document_path` in `backend/common/models.py`). Limited to 25 MB (`ATTACHMENT_MAX_BYTES` in `backend/common/utils.py`, checked by `validate_upload_size`). |
| `status` | `active` (default) or `inactive` (archived). |
| `shared_to` | Many-to-many to `Profile`: individual teammates who can open and download the document. |
| `teams` | Many-to-many to `Teams`: teams whose members can open and download the document. |
| `org` | Derived from `request.profile.org` on the server; read-only in the serializer. |
| `created_by` | User FK set on upload to `request.profile.user`. Determines ownership for edit and delete. |
| `created_at` | Inherited from `BaseModel`. Default model ordering is newest first (`-created_at`). |

In API responses, `DocumentSerializer` (`backend/common/serializer.py`) adds two computed fields:

- `teams`: each entry carries `id`, `name` and `member_count` (`team.users.count()`), so the web
  list can show a team's live size without flattening the share into individual users.
- `size_bytes`: the file size read from storage via `obj.document_file.size`, or `null` if the
  backing file is missing or unreadable (`ValueError` or `OSError`).

The model also defines `Document.file_type()`, which maps the file extension on
`document_file.url` to a category (`audio`, `video`, `image`, `pdf`, `code`, `text`, `sheet`,
`zip`, or `file`) and a Font Awesome class returned as `file_type_code` by the detail endpoint.
In the web UI, `fileKind` (`frontend/src/lib/server/v2/documents.ts`) picks specific icons for
`pdf`, spreadsheets (`xls`, `xlsx`, `csv`, `ods`, `numbers`) and text documents (`txt`, `md`,
`markdown`, `doc`, `docx`, `rtf`, `odt`), falling back to a generic file icon for everything
else.

`Document` is standalone: unlike Leads, Deals, Tasks or Tickets, it has no tags relation, no
comments or attachments sub-collections, and no custom-fields target.

## How a document moves

### Uploading

Any authenticated org member can upload a document (`POST /api/documents/`, gated by
`IsAuthenticated` and `HasOrgContext` in `DocumentListView.post`). In the web app, `/documents/new`
(`frontend/src/routes/(app)/documents/new/+page.svelte`) collects a title, a file and optional
`shared_to` / `teams` checkboxes, then posts multipart form data through `uploadDocument`
(`frontend/src/lib/server/v2/documents.ts`).

- Leaving both `shared_to` and `teams` empty is valid: the upload is saved as an unshared
  document visible only to its uploader and org admins.
- `shared_to` accepts only active profiles in the caller's org (`is_active=True`,
  `org=request.profile.org`), and `teams` accepts only teams in the caller's org. Both lists are
  parsed by `payload_id_list` (`backend/common/validators.py`).
- Files over 25 MB are refused with `400` (`"Files must be 25 MB or smaller."`).
- Duplicate titles within the same org (case-insensitive) are refused with `400`.

### Listing, filtering and archiving

`GET /api/documents/` (`DocumentListView.get`) splits results into two separately paginated
envelopes (`documents_active` and `documents_inactive`) ordered by `-id`, plus `users` (all
active profiles in the org for admins, or active `ADMIN` profiles for non-admins), `status_choices`
and a `search` boolean flag. Query parameters supported on the API are:

- `title`: case-insensitive substring match (`title__icontains`).
- `status`: `active` or `inactive`, applied to the base queryset before splitting into the two
  envelopes.
- `shared_to`: one or more profile IDs parsed with `payload_id_list`.
- `limit` and `offset`: standard `CappedLimitOffsetPagination`.

In the web app (`frontend/src/routes/(app)/documents/+page.server.ts` and `+page.svelte`):

- The list defaults to active documents only (`status=active`). Passing `?archived=1` includes
  archived (`inactive`) rows alongside active ones, and an explicit `?status=` query overrides
  the default.
- `listDocuments` (`frontend/src/lib/server/v2/documents.ts`) requests `limit=1000`, flattens
  both envelopes into one list sorted newest-first by `created_at`, and computes four summary
  counters: **Given to nobody** (neither `shared_to` nor `teams`), **Active**, **Archived** and
  **Total**.
- File sizes display in `kB` or `MB`, or a dash when `size_bytes` is `null`.
- Archiving is done by setting `status` to `inactive` on `/documents/<id>/edit`. Archived rows
  stay visible when included in the filter and can be restored by switching `status` back to
  `active`.

### Editing, replacing the file and managing shares

Editing lives at `/documents/<id>/edit` (`frontend/src/routes/(app)/documents/[id]/edit/+page.server.ts`)
and maps to `PUT` or `PATCH` on `/api/documents/<id>/` (`DocumentDetailView`). The two verbs
differ on sharing:

- **`PATCH /api/documents/<id>/`** updates `title`, `status` and optionally `document_file`
  through `DocumentCreateSerializer(partial=True)` and leaves `shared_to` and `teams` untouched.
- **`PUT /api/documents/<id>/`** updates the same fields and replaces both `shared_to` and
  `teams` with the lists in the request body (`doc.shared_to.set(...)` and
  `doc.teams.set(...)`). Omitting a list clears that relation. Both ID lists are validated via
  `payload_id_list` before any database write happens, so a malformed list returns `400` without
  leaving a partial update.
- **Preserving shares to deactivated teammates:** on `PUT`, `DocumentDetailView.put` accepts a
  profile ID in `shared_to` if the profile is active in the org **or** if the document is already
  shared with that profile (`Q(is_active=True) | Q(id__in=self.object.shared_to.all())`). You
  cannot add a new share to an inactive user, and an existing inactive share is kept only if the
  client submits it back. In the web app, `getDocumentForEdit` collects those IDs in
  `kept_shares` and posts them back when sharing changes; when sharing did not change, the web
  form sends `PATCH` instead of `PUT` (`updateDocument` in
  `frontend/src/lib/server/v2/documents.ts`).
- **Replacing the file:** choosing a new file on the edit form sends multipart `PUT` or `PATCH`
  with `document_file` while keeping the record's ID and shares. Leaving the file input empty
  sends JSON and keeps the existing file unchanged.

### Downloading

Downloads go through `GET /api/documents/<id>/download/` (`DocumentDownloadView` in
`backend/common/views/document_views.py`). In the web app, clicking a document title hits the
same-origin proxy route `/api/documents/<id>/download`
(`frontend/src/routes/api/documents/[id]/download/+server.ts`), which streams the backend
response via `streamDownload`.

- The response is streamed as an attachment (`FileResponse(..., as_attachment=True)`) using
  `document.title` (or `"document"` if blank) as the filename, not the timestamped storage path.
- If the row has no backing `document_file`, the download endpoint returns `404`
  (`"That document has no file."`), and the web list renders the title as plain text instead of
  a link.
- Direct HTTP serving of `MEDIA_ROOT` is deliberately disabled in `backend/crm/urls.py` so
  uploaded files cannot bypass per-record org and share checks.

### Deleting

`DELETE /api/documents/<id>/` (`DocumentDetailView.delete`) permanently deletes the `Document`
row and returns `200` (`{"error": false, "message": "Document deleted Successfully"}`). In the
web app, delete lives on `/documents/<id>/edit` rather than on the list table.

## Who sees what

All document endpoints require an authenticated user with an active org context
(`IsAuthenticated`, `HasOrgContext`) and scope lookups to `request.profile.org`. An ID that does
not exist or belongs to another org answers `404`.

| Action | Who is allowed | Where it is enforced |
| --- | --- | --- |
| Upload (`POST /api/documents/`) | Any authenticated member of the org | `DocumentListView.post` (`IsAuthenticated`, `HasOrgContext`) |
| List, view detail, download (`GET`) | Org admins (`is_org_admin`, including superusers), the uploader (`created_by=profile.user`), anyone in `shared_to`, or any member of a team in `teams` (`profile.user_teams`) | `_visible_to` and `may_read_document` in `backend/common/views/document_views.py` |
| Edit (`PUT`, `PATCH`) | Org admins or the uploader (`document.created_by_id == request.profile.user_id`) | `DocumentDetailView._may_write` |
| Delete (`DELETE`) | Org admins or the uploader (`document.created_by_id == request.profile.user_id`) | `DocumentDetailView._may_delete` |

A reader who has access only through `shared_to` or `teams` can open and download the document
but receives `403` on `PUT`, `PATCH` and `DELETE`. A member of the same org who is neither an
admin, the uploader, nor covered by a person or team share receives `403` on detail (`GET`) and
download (`GET /download/`) and does not see the row in the list (`GET /api/documents/`).

In the web app, `can_write` (`frontend/src/lib/server/v2/documents.ts`) hides the row's edit
link for non-writers, and `/documents/<id>/edit` returns `can_edit: false` instead of drawing the
form. The API still enforces `_may_write` and `_may_delete` independently.

For scoped API tokens, the resource key is `documents` (`backend/common/scopes.py`).

## When Documents is switched off

Switching **Documents** off in [Modules](../getting-started/modules.md) has no blockers and does
not delete stored rows or files. While the module is off:

- **Web app:** Documents disappears from navigation menus. Navigating directly to `/documents`,
  `/documents/new` or `/documents/<id>/edit` is blocked by `moduleGuard` in
  `frontend/src/routes/(app)/documents/+layout.server.ts`.
- **API and downloads:** `ROUTE_MODULES` in `backend/common/modules.py` maps `api/documents/`
  to `Requires(("documents",))`, so list, create, detail, edit, delete and
  `GET /api/documents/<id>/download/` all return `404` with `code: "module_off"`.
- **Global search and other surfaces:** `MODEL_MODULES` in `backend/common/modules.py` maps
  `"common.Document": "documents"`, so documents are excluded from global search results while
  the module is off.
- **Switching it back on:** all existing `Document` rows, their files, and their `shared_to` and
  `teams` shares return immediately.

## API summary

All routes sit under `/api/documents/` (`backend/common/urls.py`).

| Route | Method | What it does |
| --- | --- | --- |
| `/api/documents/` | `GET` | List visible active and inactive documents (`documents_active`, `documents_inactive`, `users`, `status_choices`, `search`). Filters: `title`, `status`, `shared_to`, `limit`, `offset`. |
| `/api/documents/` | `POST` | Upload a new document (`title`, `document_file`, optional `status`, `shared_to`, `teams`). Returns `201`. |
| `/api/documents/<id>/` | `GET` | Retrieve a document (`doc_obj`, `file_type_code`, `users`). |
| `/api/documents/<id>/` | `PUT` | Update fields and replace `shared_to` and `teams` (uploader or admin only). |
| `/api/documents/<id>/` | `PATCH` | Partially update `title`, `status` or `document_file` without modifying shares (uploader or admin only). |
| `/api/documents/<id>/` | `DELETE` | Permanently delete the document (uploader or admin only). |
| `/api/documents/<id>/download/` | `GET` | Stream the document file as an attachment (`may_read_document`). |

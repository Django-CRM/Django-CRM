# Knowledge base

The knowledge base holds reusable answers and guides (stored as `Solution` records) that agents
can link to support tickets and publish to customers through the
signed-in customer portal and an optional public help center.

Knowledge base is a module, **Knowledge base** (`key="knowledge_base"`), on for every org by
default; an admin can switch it off in [Modules](../getting-started/modules.md). The backend lives
in `backend/cases/` (`Solution` in `models.py`, `kb_access.py`, `kb_text.py`, `kb_views.py`,
`solution_views.py`, `solution_serializers.py`, `portal_views.py`, `portal_serializers.py`, and
`help_center_views.py`), with help center settings in `backend/common/views/org_settings_views.py`
and `HelpCenterSettingsSerializer` in `backend/common/serializer.py`. The web pages live under
`frontend/src/routes/(app)/solutions/`, `frontend/src/routes/(app)/settings/help-center/`, and
`frontend/src/routes/(no-layout)/help-center/[slug]/`.

## The article record

| Field | Notes |
| --- | --- |
| `title` | Required, up to 255 characters |
| `description` | Required body text |
| `status` | `draft` (default), `reviewed`, or `approved` |
| `is_published` | Boolean, default `false`. Controls customer visibility together with `status` |
| `org` | The owning organization (`db_table = "solution"`) |
| `cases` | Many-to-many link to support tickets (`Case`) using this article |
| `tags` | Active tags belonging to the same org, shared with leads, deals, and tickets |
| `created_by`, `updated_by` | Audit user references; serializers also expose `author` as `user.name` or email |
| `created_at`, `updated_at` | Timestamps; the internal list orders by `-updated_at, -id` |

`Solution` does not currently include categories, versioning, view counts, helpfulness feedback,
or per-article URL slugs (`backend/cases/kb_views.py` notes issue #589 for those items).

## Editorial workflow and publishing

Articles move through a three-state review workflow plus a separate publication flag:

- **Internal drafting (`draft` and `reviewed`)**: any member creates drafts, and the author or an
  org admin can edit the title, description, tags, and move an article between `draft` and
  `reviewed`.
- **Approval (`approved`)**: only an org admin can move an article to `approved`.
- **Publication (`is_published`)**: only an org admin can publish or unpublish an article, either
  through `POST /api/cases/solutions/<id>/publish/` and `unpublish/` or by changing `is_published`
  on create/update (`_wants_release` in `backend/cases/solution_views.py`).

`SolutionCreateUpdateSerializer.validate` enforces one invariant on every write that touches
`status` or `is_published`: **published implies approved**. Creating a published draft returns
`400` on `is_published`, and moving a published article back to `draft` or `reviewed` without
unpublishing it first returns `400` on `status` ("This article is published, so it cannot be moved
back to '<status>'. Unpublish it first."). `Solution.publish()` in `backend/cases/models.py` also
refuses to set `is_published = True` unless `status == "approved"`.

If neither `status` nor `is_published` is included in a `PATCH`, validation leaves that pair
unchanged so older published-draft rows can still have their text edited; the first edit that
touches either field must land on a valid combination. Similarly, `_wants_release` treats approval
and publication as *transitions*: an author fixing a typo on an already-`approved` article without
changing `status` or `is_published` is not blocked by the admin release gate. Once the article is
also published, customers read it, so only an org admin can change it: its author gets a `403`, and
`can_edit` is false for them, until an admin unpublishes it.

Tags are applied in `_apply_tags` (`backend/cases/solution_views.py`), filtered to active tags in
the requester's org. Leaving `tags` out of a `PATCH` keeps existing tags; sending `"tags": []`
clears them.

## Who sees what

Authorization is centralized in `backend/cases/kb_access.py` (`get_solution_or_404`,
`has_solution_write_access`, `assert_solution_release_access`, and `has_solution_delete_access`).
Every malformed UUID or cross-org article id returns `404`.

| Audience | What they can read | What they can change |
| --- | --- | --- |
| Org member (non-admin) | Every article in the org, regardless of `status` or `is_published` (including global search via `search_articles` in `backend/common/search_views.py`) | Create `draft`/`reviewed` articles; edit or delete their own articles; move their own articles between `draft` and `reviewed`. Cannot approve, publish, unpublish, or edit/delete another person's article (`403`) |
| Org admin | Every article in the org | Create, edit, approve, publish, unpublish, and delete any article in the org; configure the public help center |
| Signed-in customer portal contact | Only articles where `status == "approved"` **and** `is_published == True` in their org (`published_articles` in `backend/cases/portal_views.py`) | Read-only |
| Anonymous visitor (public help center) | The same `published_articles(org)` set, only when `Org.help_center_enabled` is on, the org is active, and **Knowledge base** is enabled | Read-only |

### What customers never see

`PortalSolutionSerializer` and `PortalSolutionDetailSerializer` (`backend/cases/portal_serializers.py`)
expose only `id`, `title`, `updated_at`, and (on detail) `description`. They omit:

- `status` and `is_published` (editorial state)
- `author` / `created_by` (which agent wrote the article)
- `linked_cases` (other customers' ticket ids)
- `tags` (internal agent vocabulary shared with leads and deals; used only server-side to find
  related articles)

Drafts, unpublished articles, and cross-org ids all return the same `404` body as a nonexistent
id: `{"error": "Article not found"}` in the portal and `{"error": "Not found"}` in the public
help center (`backend/cases/help_center_views.py`).

### Linked tickets visibility

On `GET /api/cases/solutions/<id>/`, `SolutionDetailSerializer.get_linked_cases`
(`backend/cases/solution_serializers.py`) filters linked tickets through `visible_cases_qs(profile)`
and returns at most 10 summary rows (`id`, `name`, `status`, `priority`, `created_at`). The
`case_count` field stays the total number of linked tickets across the org (or `0` when the
**Tickets** module is off). Linking and unlinking tickets (`POST /api/cases/<id>/solutions/` and
`DELETE /api/cases/<id>/solutions/<solution_id>/` in `backend/cases/views.py`) require write access
to the ticket (`assert_case_write_access`).

## Search, suggestions, and related articles

Shared matching and preview helpers live in `backend/cases/kb_text.py`:

- `text_match(term)` performs case-insensitive substring matching (`icontains`) against `title` or
  `description` (not full-text search).
- `snippet(text)` trims whitespace and truncates previews to `SNIPPET_MAX` (200 characters),
  appending an ellipsis (`…`) when truncated.

Each consumer builds its own queryset so visibility boundaries stay explicit:

- **Internal list (`GET /api/cases/solutions/`)**: supports `status`, `is_published`, `search`,
  and comma-separated `tags` UUID filters (`SolutionListView.get`). Returns a `totals` summary
  (`count`, `published`, `draft`, `reviewed`, `approved_unpublished`) computed across the whole
  org's knowledge base regardless of active filters.
- **Global search**: `search_articles` (`backend/common/search_views.py`) searches all articles in
  the org by `title` and `description` and is registered in `NON_OBJECT_SEARCH_SOURCES`.
- **Agent ticket suggester (`GET /api/cases/<id>/solution-suggestions/?q=&limit=`)**:
  `SolutionSuggestionsView` (`backend/cases/kb_views.py`) checks ticket read access via
  `get_case_or_404`, caps `limit` between 1 and 20 (default 5), and returns full article `body`
  alongside `snippet` for API clients that want to insert it (the web app shows only the title and
  snippet). Notice the visibility
  difference from customer endpoints: this view filters `is_published=True` without checking
  `status="approved"`. When `q` is blank, `_seed_terms` pulls up to 6 words (4+ characters) from
  the ticket name and description, falling back to the most recently updated published articles if
  nothing matches.
- **Portal deflection suggester (`GET /api/portal/articles/suggest/?q=`)**:
  `PortalArticleSuggestView` (`backend/cases/portal_views.py`) queries `published_articles(org)`
  and returns up to 3 rows (`id`, `title`, `snippet`). Unlike the agent suggester, a blank `q`
  returns `{"articles": []}` instead of seeding recent articles.
- **Related articles**: `related_articles(org, article)` (`backend/cases/portal_views.py`) finds
  other articles from `published_articles(org)` sharing at least one tag with the current article,
  ordered by `-updated_at`, capped at 3 (`id` and `title` only).

## Customer portal and public help center

The same `published_articles(org)` set powers two customer-facing surfaces:

- **Signed-in customer portal**: `GET /api/portal/articles/`, `GET /api/portal/articles/<id>/`,
  and `GET /api/portal/articles/suggest/?q=`. See [Customer portal API](../api/customer-portal.md#help-articles).
- **Public help center (opt-in)**: anonymous, indexable pages served by the frontend at
  `/help-center/<slug>` (plus `/help-center/<slug>/articles/<id>` and
  `/help-center/<slug>/sitemap.xml`), backed by `GET /api/public/help/<slug>/` and
  `GET /api/public/help/<slug>/articles/<id>/` (`backend/cases/help_center_views.py`). Note the
  path distinction: `/help` inside the signed-in app serves the user's own support tickets, not
  the public help center.

### Configuring the public help center

Help center settings live on `Org` (`help_center_enabled`, default `False`, and `help_center_slug`,
nullable). Any member can read `GET /api/org/help-center/`; only org admins (or superusers, via
`may_configure`) can change it via `PATCH /api/org/help-center/` or `/settings/help-center`
(`HelpCenterSettingsView` in `backend/common/views/org_settings_views.py`).

`validate_help_center_slug` (`backend/common/validators.py`) and `HelpCenterSettingsSerializer`
(`backend/common/serializer.py`) enforce these rules:

- Whitespace is stripped and the slug is lowercased; a blank slug is stored as `NULL`.
- From django-crm 1.78.4 an address stays with the organization that used it, even after it moves to
  another one, so old links never open somebody else's help center. That organization may take it back. An
  organization can use 10 addresses in all.
- Length must be 3 to 50 characters (`HELP_CENTER_SLUG_MIN`, `HELP_CENTER_SLUG_MAX`).
- Only lowercase ASCII letters, digits, and single internal hyphens are allowed
  (`^[a-z0-9]+(?:-[a-z0-9]+)*$`).
- Reserved names (such as `admin`, `api`, `app`, `help`, `login`, `portal`, `settings`, and
  others in `HELP_CENTER_RESERVED_SLUGS`) are rejected.
- Uniqueness is case-insensitive across orgs, backed by the `org_help_center_slug_ci_unique`
  database constraint.
- `help_center_enabled` cannot be turned on without a slug (`org_help_center_enabled_needs_slug`).

The public API sends no auth checks (`authentication_classes = []`), resolves the org from the
slug first, sets Postgres RLS context with `set_rls_context(org.id)`, and returns only the org's
display name in the header (the logo is omitted because signed storage URLs expire). Search query
`q` is truncated to 200 characters (`SEARCH_MAX`), and pagination defaults to 20 with a cap of 100
(`HelpCenterPagination`).

### Rate limits

`PublicHelpCenterView` applies two throttles (`backend/cases/help_center_views.py`):

- **`HELP_CENTER_THROTTLE_IP`** (default `600/hour`): per client IP via `client_ip(request)`.
  Because the SvelteKit frontend renders these pages server-side and calls the API itself, all
  visitors share the frontend server's bucket unless `RELAY_SECRET` is configured on both the API
  and web app so the visitor's real IP is relayed signed.
- **`HELP_CENTER_THROTTLE_GLOBAL`** (default `10000/hour`): per help center slug across all
  visitors, so one busy help center does not use up the limit of another.

See [Environment variables](../reference/environment-variables.md) for the full throttle settings.

## Web routes

- `/solutions`: article list with status and tag filters, a **Published** preset, and an inline
  publish action for admins
  (`frontend/src/routes/(app)/solutions/+page.server.ts`).
- `/solutions/new`: create an article.
- `/solutions/<id>`: view an article, move review status, publish/unpublish, delete, and see
  linked tickets the viewer may open (`frontend/src/routes/(app)/solutions/[id]/+page.server.ts`).
- `/solutions/<id>/edit`: edit title, description, status, and tags. Publishing is on the article
  page and the list.
- `/settings/help-center`: view or (for admins) toggle the public help center and choose its slug.
- `/help-center/<slug>`, `/help-center/<slug>/articles/<id>`, and
  `/help-center/<slug>/sitemap.xml`: public, unauthenticated help center pages.

## When Knowledge base or Tickets is switched off

Nothing is deleted when a module is switched off in [Modules](../getting-started/modules.md). The
gates are declared in `backend/common/modules.py` (`ROUTE_MODULES`, `NAMESPACE_MODULES`, and
`VIEW_CHECKED_ROUTES`).

| Surface | Requirement | Behavior while off |
| --- | --- | --- |
| `/solutions` web pages | Knowledge base | Guarded by `moduleGuard` in `(app)/solutions/+layout.server.ts`; module leaves menus |
| Global search | Knowledge base | Articles are excluded from `GET /api/search/` |
| `api/cases/solutions/...` | Knowledge base | `404` from `route_refusal` with the standard off-module body |
| `api/org/help-center/` | Knowledge base | `404` raised in `HelpCenterSettingsView.initial` (since `/api/org/` is exempt from middleware gating) |
| `api/portal/articles/` and `api/portal/articles/<id>/` | Knowledge base | `404` `{"error": "Article not found"}` |
| `api/portal/articles/suggest/` | Knowledge base | `200` `{"articles": []}` so the deflection panel simply renders empty (`PortalArticleSuggestView.closed`) |
| `/api/public/help/<slug>/...` (`public_help`) | Knowledge base | `PublicHelpCenterView._org` returns `None`, answering `404` `{"error": "Not found"}` |
| `api/cases/<id>/solutions/` and `api/cases/<id>/solution-suggestions/` | Tickets and Knowledge base | `404` from `route_refusal` when either module is off |
| Ticket detail `solutions` list | Knowledge base | Filtered to empty via `only_available(org, "knowledge_base", ...)` in `backend/cases/views.py` |
| Article `case_count` and `linked_cases` | Tickets | Return `0` and `[]` while **Tickets** is off (`SolutionSerializer.get_case_count` and `SolutionDetailSerializer.get_linked_cases`) |

For the full list of API endpoints and payloads, see [Cases API](../api/cases.md) and
[Customer portal API](../api/customer-portal.md).

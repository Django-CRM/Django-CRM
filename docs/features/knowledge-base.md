# Knowledge base

A knowledge base article is a reusable answer: a title and a body, filed
under tags, linked to the tickets that used it. Agents write and review
articles inside the app; customers see only the ones that have been approved
and published, in the portal and in the public help center. An admin can
switch the Knowledge base module off in
[Modules](../getting-started/modules.md), which takes articles, the help
center and portal articles down with it.

The code is `Solution` in `backend/cases/models.py`, the agent-facing views
in `backend/cases/solution_views.py` and `backend/cases/kb_views.py`, the
customer-facing ones in `backend/cases/portal_views.py`, and the pages
under `frontend/src/routes/(app)/solutions/` and
`frontend/src/routes/(app)/help/`.

## The record

| Field | Notes |
| --- | --- |
| `title` | The article's heading. |
| `description` | The body. Agent suggestions and portal previews show a 200-character snippet of it (`snippet` in `backend/cases/kb_text.py`). |
| `status` | `draft` (the default), `reviewed`, or `approved`. |
| `is_published` | The customer-visibility switch. Only `approved` articles can be published. |
| `cases` | Tickets the article is linked to. |
| `tags` | Filing tags, shared with leads, deals and tickets. Agents see them; customers never do (they only find related articles through them). |
| `org` | Set by the server from the caller's session. |

## How it moves

An article starts as a `draft`. The author (or an admin) edits it and moves
it to `reviewed`. Approving it and publishing it are separate admin-only
acts, enforced in `backend/cases/kb_access.py` and
`SolutionPublishView`/`SolutionUnpublishView`: an author cannot approve
their own article. Publishing an article that is not `approved` answers
`400`. Unpublishing uses the same admin-only rule as publishing.

Customers only ever see articles that are both `is_published` and
`approved` (`published_articles` in `backend/cases/portal_views.py`). That
pairing is checked on read as well as on write, so a published draft
created before the pairing was enforced is never shown to a customer.

Inside the app, every member of the org can read every article, published
or not. While answering a ticket, an agent gets suggestions from published
articles whose title or body contains the search term, seeded from the
ticket's own name and description when no term is given
(`SolutionSuggestionsView` in `backend/cases/kb_views.py`).

## Who sees what

- **Read (agents)**: every member of the org, in any status.
- **Write** (title, body, and moving `draft` to `reviewed`): the article's
  author or an org admin.
- **Release** (approving, publishing, unpublishing): org admins only.
- **Delete**: the article's author or an org admin.
- **Customers**: only published and approved articles, in the signed-in
  portal and in the public help center. The help center is rate limited per
  client IP (`HELP_CENTER_THROTTLE_IP`, default `600/hour`) and per help
  center (`HELP_CENTER_THROTTLE_GLOBAL`, default `10000/hour`); see
  [Environment variables](../reference/environment-variables.md).

## The API

Agent-facing routes are under `/api/cases/solutions/`; customer-facing
ones under `/api/portal/articles/` and `/api/public/help/`.

| Route | What it does |
| --- | --- |
| `GET /api/cases/solutions/` | List articles, filtered by `status`, `is_published`, `search` (title and body) and `tags`. |
| `POST /api/cases/solutions/` | Create an article. |
| `GET /api/cases/solutions/<id>/` | One article. |
| `PUT` / `PATCH /api/cases/solutions/<id>/` | Edit an article. |
| `DELETE /api/cases/solutions/<id>/` | Delete an article. |
| `POST /api/cases/solutions/<id>/publish/` | Publish an approved article (admin). |
| `POST /api/cases/solutions/<id>/unpublish/` | Unpublish an article (admin). |
| `GET /api/cases/<id>/solution-suggestions/?q=` | Published articles matching a term, or seeded from the ticket. |
| `GET /api/portal/articles/` | Published, approved articles for portal contacts. |
| `GET /api/public/help/` | The public help center. |

## Modules

| Route | Needs |
| --- | --- |
| `/api/cases/solutions/...` | Knowledge base |
| `/api/cases/<id>/solutions/...`, `/api/cases/<id>/solution-suggestions/` | Tickets and Knowledge base |
| `/api/org/help-center/`, `/api/portal/articles/`, `/api/public/help/` | Knowledge base |

While Knowledge base is switched off its routes answer as every off module
does ([Modules (API)](../api/modules.md#what-an-off-module-answers)), and
the public help center goes offline.

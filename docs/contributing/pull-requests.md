# Pull requests

## Before you open one

Claim the issue first: comment `/assign` on it, and start once it is assigned to you, so two people
never build the same thing. `/unassign` hands it back. It works on issues labelled `good first issue`
or `help wanted`, two at a time per person (`.github/workflows/claim-issue.yml`). Maintainers fix
issues labelled `Critical` themselves, right away. For any other issue, comment with how you would
build it and wait for a reply.

`CONTRIBUTING.md` (repo root) lays out the process this page assumes: branch from `master` with a
descriptive name, keep the change focused rather than mixing in unrelated edits, include tests where
practical, and update documentation when behavior, setup, or a public API changes. Its own checklist
is worth re-reading right before you open a PR:

- The issue is assigned to you.
- The change is focused and does not include unrelated edits.
- Relevant backend and frontend checks pass. See [Development setup](development-setup.md) and
  [Testing](testing.md) for what to run locally before pushing.
- Tests cover new or changed behavior where practical. See
  [Security rules](security-rules.md#prove-permission-checks-can-fail) specifically if the change
  touches a permission check.
- Required migrations are included. See [What CI runs](#what-ci-runs) below for what happens if
  one is missing.
- Documentation is updated.
- No credentials, tokens, or private data are committed.

In the PR description itself: explain what changed and why, how you tested it, and include
screenshots for any visible UI change.

## What CI runs

`.github/workflows/tests.yml` runs on every push to any branch and on every pull request against
`master`, when `backend/`, `frontend/`, `docs/`, the Docker files or the workflow itself changed. In
your fork, a push runs it there if you have enabled Actions; the pull request runs it here.

`master` takes changes only through a pull request. **Tests passed** is the check it needs: it waits
for the run above, and passes at once when nothing that CI covers changed
(`.github/workflows/tests-passed.yml`).

**`backend-tests`** runs the backend suite on PostgreSQL, split across four machines, so one failing
test shows as one failing part.
**`backend-tests-rls`** runs the tenant isolation tests, and **`backend-coverage`** combines the
four parts. See [Testing](testing.md#what-ci-runs) for what each covers.

**`backend-lint`** runs ruff and `makemigrations --check --dry-run`. **A model change without a
matching migration fails it**: generate and commit the migration
(`uv run python manage.py makemigrations`) before you push.

**`package-build`** installs the built wheel in a clean environment, and **`production-stack`** starts
the production Docker setup.

**`frontend-checks`** installs with `pnpm install --frozen-lockfile`, then runs a Prettier check (a
formatting difference is reported as a warning, not a failure: see
[Code style](code-style.md#frontend)), `pnpm eslint .` (this one does fail the job), `pnpm check`
(svelte-check), and finally `pnpm build`.

**`docs-build`** installs the `docs` dependency group (`uv sync --frozen --group docs`) and runs

```bash
uv run mkdocs build --strict -f ../mkdocs.yml -d site
```

`--strict` fails the build on a broken nav entry or a broken internal link target that doesn't
exist. A second step then runs `common/tests/test_docs_build_excludes_internal.py`, which rebuilds
the site again and asserts that nothing under `docs/superpowers/` or `docs/design/`, internal specs
and plans, excluded via `exclude_docs` in `mkdocs.yml`. Ends up published in the output. If you add
a documentation page, `mkdocs build --strict` is the same command you can run locally first; see
[Development setup](development-setup.md#backend) for the `uv run --group docs` invocation.

## Review expectations

Backend Python style is not enforced by CI (see [Code style](code-style.md#python) for why). A
reviewer may still ask you to match the surrounding file's formatting even though no bot will flag
it automatically. Frontend style mostly is enforced (ESLint failures and type errors block the
build; Prettier differences only warn). Flutter has no CI at all, so `dart format .` and `flutter
analyze` before opening a PR are the only check that happens for mobile changes.

Beyond style, expect review to focus on the two things this codebase treats as non-negotiable: every
new or changed queryset filtering by `org=request.profile.org` (or being covered by RLS with a test
proving it. See [Adding an org-scoped model](adding-an-org-scoped-model.md)), and every new or
changed permission check being provable in both directions. See
[Security rules](security-rules.md#prove-permission-checks-can-fail). A PR that adds an endpoint
without a test for the rejected/forbidden path, not just the happy path, is the single most common
thing to get asked to add here.

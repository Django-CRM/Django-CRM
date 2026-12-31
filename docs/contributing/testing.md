# Testing

## Running tests

From `backend/`:

```bash
uv run pytest
```

`backend/pytest.ini` sets `addopts` to include coverage by default,
`--cov=. --cov-config=../.coveragerc --cov-report=term-missing --cov-report=html:htmlcov
--cov-report=xml:coverage.xml`, alongside `--strict-markers --tb=short -v`. So a plain `uv run
pytest` always computes coverage and writes `backend/htmlcov/` and `backend/coverage.xml`, even for
a single test file.

Scope a run to one app, one file, or a keyword the same way you would with any pytest project:

```bash
uv run pytest accounts/tests/                    # one app's test package
uv run pytest leads/tests/test_leads_kanban.py    # one file
uv run pytest -k "test_org_isolation"             # by keyword: matches the cross-tenant
                                                   #   isolation test present in most API test
                                                   #   modules (leads, cases, contacts, ...)
```

## Fast iteration

Coverage instrumentation and the three report formats above add real overhead. For the
edit-run-edit loop, drop coverage and stop at the first failure:

```bash
uv run pytest --no-cov -x
```

For the whole suite, spread it across your CPU cores with `pytest-xdist`, as CI does. It cuts a
full run to about a quarter of the time:

```bash
uv run pytest -n auto --no-cov
```

The first worker runs the migrations and the others copy its database. Mark a test that migrates back
and forth itself with `runs_migrations`: each takes about a minute, and CI spreads them over its
machines.

Parallel workers must collect identical tests, so a parametrized value can never be random (a
`uuid4()` in a `parametrize` list fails collection); use a fixed literal instead.

`--strict-markers` (also set in `addopts`) means a typo'd **custom** marker fails the run immediately
rather than being silently ignored. Every custom marker you use has to be declared in `pytest.ini`'s
`markers` list. It doesn't touch markers a plugin registers itself, like `@pytest.mark.django_db`
(from `pytest-django`). Those work without appearing in `pytest.ini` at all, which is why every
example on this page uses `django_db` freely alongside the ones that are declared.

## Markers

`pytest.ini` declares one custom marker:

```ini
markers =
    postgres_only: marks tests that require PostgreSQL
```

`postgres_only` marks the tests that need a real PostgreSQL: RLS policy state, isolation behaviour
under a role that RLS binds, and session-scoped connection state. List them with
`uv run pytest -m postgres_only --collect-only -q`.

## The SQLite caveat

`crm.test_settings` (`backend/crm/test_settings.py`) is the settings module `pytest.ini` points at,
and its `DATABASES` is hardcoded to an in-memory SQLite database, not read from an environment
variable, not conditional on anything. Its own module docstring states why: "RLS (Row-Level
Security) is PostgreSQL-only and is skipped on SQLite." That means **the default `uv run pytest`
run never exercises a single RLS policy**. Every test runs against a database engine that has no
concept of row security at all. Everything you'd normally rely on RLS to catch, an org-filter bug
included, is invisible to this default suite; only the explicit `Model.objects.filter(org=...)` in
application code is being tested. See [Multi-tenancy and RLS](../architecture/multi-tenancy-and-rls.md#the-two-layer-contract)
for why that ORM filter has to be correct on its own merits, independent of RLS.

The `postgres_only` tests close part of that gap. Under SQLite they all skip, so a green
default run tells you nothing about them. Run them for real with `crm.test_settings_postgres`,
which changes only the database and reads the same `DB*` variables as the application:

```bash
DJANGO_SETTINGS_MODULE=crm.test_settings_postgres DBUSER=<role> DBPASSWORD=<password> \
  uv run pytest --no-cov -m postgres_only
```

**The role must not be a superuser or have `BYPASSRLS`.** Either one bypasses every policy, so the
isolation assertions pass whether or not a policy exists. It needs `CREATEDB` so pytest-django can
build the test database. See [PostgreSQL and RLS](../self-hosting/postgresql-and-rls.md#verifying-isolation)
for setting that role up, and for `manage.py manage_rls --test`, which checks isolation on a real
database outside the suite.

## The schema contract

The web app's API types are generated from the OpenAPI schema, so a schema that is missing or
wrong becomes a wrong type there. An autouse fixture, `_schema_contract` in
`backend/common/testing.py` (re-exported by `backend/conftest.py`), checks every JSON response a test
receives from an `/api/` endpoint against that schema (`backend/common/schema_contract.py`). The
schema is generated from the running URLconf, so a downstream suite that imports the fixture checks
its own endpoints as well. A response the schema does not describe, or describes
wrongly, fails the test with a teardown error that starts `SCHEMA-GAP`, followed by the operation,
the place in the body and what is wrong.

Fix it by describing what the view returns: `@extend_schema(responses=...)`, usually an
`inline_serializer(name="<Thing>Response", ...)` envelope, or a typed `SerializerMethodField`. Do
not change the view to fit the schema. There is no allowlist: every operation a test calls has to
conform, so a new endpoint ships with its response described.

Two things to know:

- **Only exercised operations are checked, and CI makes sure that is all of them.** It adds up what
  its four parts checked, and fails with a list of every JSON success reply in the schema that
  no test response was checked against. Locally, in one run: `uv run pytest --no-cov --contract-coverage`.
- **Every field of a model serializer's response is required**, since a `ModelSerializer` always
  sends every field. The `AutoSchema` subclass in `backend/common/custom_openapi.py` marks them so.
  A model serializer that leaves a key out for some callers lists it in
  `CONDITIONAL_RESPONSE_FIELDS` there. Plain serializers, `inline_serializer` envelopes included,
  keep their own `required` flags: a key the view sometimes omits is `required=False`.

## What CI runs

`.github/workflows/tests.yml` runs the backend suite on PostgreSQL only, the database every deployment
uses, in two parts:

1. **As the superuser**: the whole suite minus `postgres_only`, with coverage. `pytest-split` divides
   it between four machines, and `backend-coverage` combines the parts to judge coverage and contract
   coverage. RLS is inert under a superuser, so this run proves nothing about isolation.
2. **As `crm_ci`**, a `NOSUPERUSER NOBYPASSRLS` role, running only the `postgres_only` tests. This is
   the run that tests tenant isolation. It is separate because the shared fixtures insert rows with no
   `app.current_org` set, which a policy-bound role refuses.

SQLite is for quick local runs. It creates the tables straight from the models and skips
`postgres_only` tests, so run a change that touches SQL, constraints or RLS on PostgreSQL too.

Replaying every migration takes about a minute, so CI does it once: `backend/scripts/restore_test_database.sh`
keeps a dump of the migrated database in the Actions cache, and jobs restore it in a second or two. The
cache key covers the migrations, `common/rls` and `uv.lock`, so changing any of them builds a new one.

Trim as you go. When you change a feature, merge or remove tests of it that repeat each other, in the
same pull request. If one function checks every field, use each field and each bad value once rather
than every combination. Keep every case that covers who may see or change a record, tenant isolation,
or a bug that really happened.

Do not test what Django or Flutter already guarantees, such as a default value or a table name. On the
phone, check a layout at the largest text size it must fit, since smaller text needs less room.

Do not test an old data migration by migrating backwards and forwards. It takes up to a minute per
test, and a released migration never changes. Check it by hand while writing it, and put logic worth
keeping in a function with its own test.

`backend-lint` runs ruff and the migration check (`makemigrations --check --dry-run`). The migration check fails the build when a model change is missing its
migration; see [Pull requests](pull-requests.md#what-ci-runs) for what that means for your workflow.

"""Shared pytest fixtures for Django CRM backend tests.

The definitions live in :mod:`common.testing` so that they ship inside the
wheel; see that module's docstring for why. This file re-exports them so pytest
discovers the fixtures at the repository root and so the twenty test modules
that already say ``from conftest import rls_org`` keep working.

Every name is listed explicitly rather than star-imported. A star import skips
names beginning with an underscore, which would silently drop
``_use_db`` and ``_restore_rls_context_after_each_request``: both are
``autouse``, so losing them does not fail loudly, it just stops granting
database access and stops restoring the RLS context after each request. That is
not a hypothetical. The enterprise suite re-exported this file with
``from community_conftest import *`` and has been missing both fixtures the
whole time.
"""

from pathlib import Path

import pytest
from django.db import connection
from pytest_django.plugin import blocking_manager_key

from common.testing import (  # noqa: F401
    _make_authenticated_client,
    _restore_rls_context_after_each_request,
    _schema_contract,
    _use_db,
    admin_client,
    admin_profile,
    admin_user,
    clear_rls_context,
    django_db_modify_db_settings,
    drop_database_copy,
    org_a,
    org_b,
    org_b_client,
    profile_b,
    regular_user,
    restore_rls_context,
    rls_org,
    set_rls_context,
    unauthenticated_client,
    user_b,
    user_client,
    user_profile,
)


def pytest_addoption(parser):
    parser.addoption(
        "--contract-coverage",
        action="store_true",
        help="Fail a passing full run if any JSON success reply in the API "
        "schema was never checked against a test response.",
    )
    parser.addoption(
        "--contract-checked-out",
        metavar="FILE",
        help="Write the operations this run checked to FILE, for "
        "`python -m common.schema_contract` to judge several partial runs together.",
    )


@pytest.fixture(scope="session")
def django_db_use_migrations(django_db_use_migrations):
    """SQLite gets its tables straight from the models: replaying every
    migration takes about a minute, and none of them shapes a SQLite run.
    PostgreSQL replays them, since they create the RLS policies."""
    return django_db_use_migrations and connection.vendor == "postgresql"


def pytest_collection_modifyitems(items):
    if connection.vendor != "postgresql":
        skip = pytest.mark.skip(reason="needs PostgreSQL")
        for item in items:
            if item.get_closest_marker("postgres_only"):
                item.add_marker(skip)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node, error):
    # pytest-xdist: each worker checks its own share of the suite, so the
    # controller merges every worker's checked operations before reporting.
    from common.schema_contract import CHECKED

    CHECKED.update(getattr(node, "workeroutput", {}).get("contract_checked", ()))


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    if getattr(config.option, "numprocesses", None):
        with config.stash[blocking_manager_key].unblock():
            drop_database_copy()
    out = config.getoption("--contract-checked-out")
    if not (out or config.getoption("--contract-coverage")):
        return
    from common.schema_contract import CHECKED, unchecked_operations

    if hasattr(config, "workeroutput"):
        config.workeroutput["contract_checked"] = sorted(CHECKED)
        return
    if out:
        Path(out).write_text("".join(f"{key}\n" for key in sorted(CHECKED)))
        return
    if exitstatus != 0:
        return
    missing = unchecked_operations()
    if missing:
        report = session.config.pluginmanager.get_plugin("terminalreporter")
        report.write_line(
            "\nCONTRACT-COVERAGE: no test checks the success reply of:", red=True
        )
        for key in missing:
            report.write_line(f"  {key}", red=True)
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture
def no_signing_code(request):
    """`org_a` lets a client accept an estimate without the emailed code, for
    tests about what accepting does (`invoices.signing` has its own)."""
    org = request.getfixturevalue("org_a")
    org.confirm_signer_email = False
    org.save(update_fields=["confirm_signer_email"])

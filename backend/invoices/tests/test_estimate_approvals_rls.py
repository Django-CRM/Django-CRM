"""Approval rules and requests under row-level security: an org reads and
writes its own only (PostgreSQL only)."""

import pytest
from django.db import ProgrammingError, connection, transaction

from conftest import rls_org
from invoices.approvals import EstimateApproval, EstimateApprovalRule
from invoices.models import Estimate

pytestmark = pytest.mark.postgres_only


def test_rules_and_requests_stay_in_their_org(
    org_a, org_b, admin_profile, admin_user, profile_b
):
    if connection.vendor != "postgresql":
        pytest.skip("Row-level security is a PostgreSQL feature")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"
        )
        if cursor.fetchone()[0]:
            pytest.skip("Needs a role row-level security binds, as in CI")

    with rls_org(org_a):
        rule = EstimateApprovalRule.objects.create(org=org_a, name="Everything")
        estimate = Estimate.objects.create(
            org=org_a, title="Quote", currency="USD", created_by=admin_user
        )
        EstimateApproval.objects.create(
            org=org_a,
            estimate=estimate,
            rule=rule,
            fingerprint="x",
            requested_by=admin_profile,
        )
        assert EstimateApprovalRule.objects.count() == 1
        assert EstimateApproval.objects.count() == 1

    with rls_org(org_b):
        assert not EstimateApprovalRule.objects.exists()
        assert not EstimateApproval.objects.exists()
        with pytest.raises(ProgrammingError), transaction.atomic():
            EstimateApprovalRule.objects.create(org=org_a, name="Planted")

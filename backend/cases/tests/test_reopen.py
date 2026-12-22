"""
Tests for the Tier-1 reopen feature: cases/signals.py auto-reopen on customer
reply + ReopenPolicy API.

See docs/cases/tier1/reopen.md.
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from cases.models import Case, ReopenPolicy
from cases.signals import maybe_reopen_for_inbound_email
from common.models import Activity, Comment
from conftest import rls_org


def _close_case(case, *, days_ago=1):
    """Close a case and backdate closed_on to simulate elapsed time."""
    case.status = "Closed"
    case.closed_on = timezone.localdate() - timedelta(days=days_ago)
    # Used on both tenants' cases by the org-scoping test, and the isolation
    # policy governs UPDATE as well as INSERT.
    with rls_org(case.org):
        case.save()
    return case


def _post_external_comment(case, *, text="customer reply"):
    """Simulate a customer/email-to-ticket comment (no commented_by)."""
    # `comment` is org-scoped and this helper is used on both tenants' cases
    # by the org-scoping test.
    with rls_org(case.org):
        return Comment.objects.create(
            comment=text,
            content_type=ContentType.objects.get_for_model(case),
            object_id=case.pk,
            commented_by=None,
            is_internal=False,
            org=case.org,
        )


def _latest_activity(case, action):
    return (
        Activity.objects.filter(entity_type="Case", entity_id=case.pk, action=action)
        .order_by("-created_at")
        .first()
    )


@pytest.mark.django_db
class TestReopenSignal:
    def test_external_reply_within_window_reopens(self, case_a):
        _close_case(case_a, days_ago=2)
        _post_external_comment(case_a)

        case_a.refresh_from_db()
        assert case_a.status == "Pending"
        assert case_a.closed_on is None

        reopened = _latest_activity(case_a, "REOPENED")
        assert reopened is not None
        assert reopened.metadata.get("to_status") == "Pending"
        assert reopened.metadata.get("days_since_close") == 2

    def test_external_reply_out_of_window_does_not_reopen(self, case_a):
        _close_case(case_a, days_ago=30)
        _post_external_comment(case_a)

        case_a.refresh_from_db()
        assert case_a.status == "Closed"
        # The COMMENT activity row carries the out_of_reopen_window flag.
        comment_row = _latest_activity(case_a, "COMMENT")
        assert comment_row is not None
        assert comment_row.metadata.get("out_of_reopen_window") is True
        # No REOPENED row was emitted.
        assert _latest_activity(case_a, "REOPENED") is None

    def test_agent_comment_does_not_reopen(self, case_a, admin_profile):
        _close_case(case_a, days_ago=2)
        Comment.objects.create(
            comment="cleanup note",
            content_type=ContentType.objects.get_for_model(case_a),
            object_id=case_a.pk,
            commented_by=admin_profile,
            is_internal=False,
            org=case_a.org,
        )

        case_a.refresh_from_db()
        assert case_a.status == "Closed"
        assert _latest_activity(case_a, "REOPENED") is None

    def test_internal_external_comment_does_not_reopen(self, case_a):
        # commented_by=None but is_internal=True should still not reopen.
        # Realistically internal notes always have commented_by, but the
        # gating must still work if both flags somehow agree.
        _close_case(case_a, days_ago=2)
        Comment.objects.create(
            comment="internal cleanup",
            content_type=ContentType.objects.get_for_model(case_a),
            object_id=case_a.pk,
            commented_by=None,
            is_internal=True,
            org=case_a.org,
        )

        case_a.refresh_from_db()
        assert case_a.status == "Closed"

    def test_non_closed_status_does_not_reopen(self, case_a):
        # Rejected and Duplicate should NOT reopen even on an external reply.
        case_a.status = "Rejected"
        case_a.closed_on = timezone.localdate() - timedelta(days=2)
        case_a.save()

        _post_external_comment(case_a)

        case_a.refresh_from_db()
        assert case_a.status == "Rejected"
        assert _latest_activity(case_a, "REOPENED") is None

    def test_policy_disabled_blocks_reopen(self, case_a, org_a):
        ReopenPolicy.objects.create(org=org_a, is_enabled=False)
        _close_case(case_a, days_ago=2)

        _post_external_comment(case_a)

        case_a.refresh_from_db()
        assert case_a.status == "Closed"
        assert _latest_activity(case_a, "REOPENED") is None

    def test_policy_window_is_honored(self, case_a, org_a):
        ReopenPolicy.objects.create(
            org=org_a, is_enabled=True, reopen_window_days=3, reopen_to_status="Pending"
        )
        _close_case(case_a, days_ago=5)

        _post_external_comment(case_a)
        case_a.refresh_from_db()
        assert case_a.status == "Closed"

        # Try a fresh case within the new window.
        case_a.status = "Closed"
        case_a.closed_on = timezone.localdate() - timedelta(days=2)
        case_a.save()
        _post_external_comment(case_a)
        case_a.refresh_from_db()
        assert case_a.status == "Pending"

    def test_custom_reopen_status(self, case_a, org_a):
        ReopenPolicy.objects.create(
            org=org_a, is_enabled=True, reopen_to_status="Assigned"
        )
        _close_case(case_a, days_ago=1)
        _post_external_comment(case_a)
        case_a.refresh_from_db()
        assert case_a.status == "Assigned"


def _reopen_by_portal_reply(case):
    _post_external_comment(case)


def _reopen_by_email(case):
    maybe_reopen_for_inbound_email(case, SimpleNamespace(pk=uuid4()))


@pytest.mark.django_db
@pytest.mark.parametrize("reopen", [_reopen_by_portal_reply, _reopen_by_email])
class TestReopenPausesSLA:
    """A reopen skips the save signals, so it has to start the pause itself."""

    def test_reopen_to_pending_pauses_the_sla_clock(self, case_a, reopen):
        _close_case(case_a, days_ago=2)
        reopen(case_a)

        case_a.refresh_from_db()
        assert case_a.status == "Pending"
        assert case_a.sla_paused_at is not None

    def test_reopen_to_another_status_leaves_the_clock_running(
        self, case_a, org_a, reopen
    ):
        ReopenPolicy.objects.create(org=org_a, reopen_to_status="Assigned")
        _close_case(case_a, days_ago=2)
        reopen(case_a)

        case_a.refresh_from_db()
        assert case_a.status == "Assigned"
        assert case_a.sla_paused_at is None


@pytest.mark.django_db
class TestReopenPolicyAPI:
    URL = "/api/cases/reopen-policy/"

    def test_get_creates_default_policy_for_admin(self, admin_client, org_a):
        response = admin_client.get(self.URL)
        assert response.status_code == 200
        body = response.json()
        assert body["is_enabled"] is True
        assert body["reopen_window_days"] == 7
        assert body["reopen_to_status"] == "Pending"
        assert body["notify_assigned"] is True
        assert ReopenPolicy.objects.filter(org=org_a).count() == 1

    def test_get_forbidden_for_non_admin(self, user_client):
        response = user_client.get(self.URL)
        assert response.status_code == 403

    def test_put_updates_policy(self, admin_client, org_a):
        # Pre-create so the PUT modifies it.
        ReopenPolicy.objects.create(org=org_a)

        response = admin_client.put(
            self.URL,
            {"is_enabled": False, "reopen_window_days": 14, "reopen_to_status": "New"},
            format="json",
        )
        assert response.status_code == 200, response.content
        policy = ReopenPolicy.objects.get(org=org_a)
        assert policy.is_enabled is False
        assert policy.reopen_window_days == 14
        assert policy.reopen_to_status == "New"

    def test_put_rejects_terminal_status(self, admin_client):
        response = admin_client.put(
            self.URL, {"reopen_to_status": "Closed"}, format="json"
        )
        assert response.status_code == 400

    def test_put_rejects_out_of_range_window(self, admin_client):
        response = admin_client.put(self.URL, {"reopen_window_days": 0}, format="json")
        assert response.status_code == 400

        response = admin_client.put(
            self.URL, {"reopen_window_days": 1000}, format="json"
        )
        assert response.status_code == 400

    def test_cross_org_isolation(self, admin_client, org_b_client, org_a):
        # Admin sets policy in org_a.
        admin_client.put(
            self.URL,
            {"is_enabled": False, "reopen_window_days": 14},
            format="json",
        )
        # Org B's view returns its own (default) policy, not org_a's.
        response = org_b_client.get(self.URL)
        assert response.status_code == 200
        body = response.json()
        assert body["is_enabled"] is True
        assert body["reopen_window_days"] == 7


@pytest.mark.django_db
class TestReopenAnalytics:
    """The three settings-page metrics returned alongside the policy, all built
    from the real reopen path (create a comment, let the signal fire)."""

    URL = "/api/cases/reopen-policy/"

    def _make_case(self, org):
        # Seeded into another tenant: the insert-check policy compares
        # against `app.current_org`, so writing this row means being that
        # tenant for the length of the write.
        with rls_org(org):
            return Case.objects.create(
                org=org, name="C", status="New", priority="Normal"
            )

    def test_reopened_last_30d_counts_reopens(self, admin_client, org_a):
        case = self._make_case(org_a)
        _close_case(case, days_ago=2)  # within the default 7-day window
        _post_external_comment(case)  # → reopens, emits a REOPENED activity
        case.refresh_from_db()
        assert case.status != "Closed"  # sanity: it actually reopened

        data = admin_client.get(self.URL).json()
        assert data["reopened_last_30d"] == 1
        assert data["replies_after_window_30d"] == 0

    def test_replies_after_window_uses_the_signal_flag(self, admin_client, org_a):
        case = self._make_case(org_a)
        _close_case(case, days_ago=30)  # past the window
        _post_external_comment(case)  # → out_of_window, flags the COMMENT row
        case.refresh_from_db()
        assert case.status == "Closed"  # sanity: it did NOT reopen

        data = admin_client.get(self.URL).json()
        assert data["replies_after_window_30d"] == 1
        assert data["reopened_last_30d"] == 0

    def test_median_unions_reopened_and_still_closed(self, admin_client, org_a):
        reopened = self._make_case(org_a)
        _close_case(reopened, days_ago=2)
        _post_external_comment(reopened)  # reopened → delta 2 (activity metadata)

        stale = self._make_case(org_a)
        _close_case(stale, days_ago=10)
        _post_external_comment(stale)  # out of window, still Closed → delta 10

        data = admin_client.get(self.URL).json()
        assert data["median_days_to_reply"] == 6  # median([2, 10])
        assert data["reopened_last_30d"] == 1
        assert data["replies_after_window_30d"] == 1

    def test_analytics_are_org_scoped(self, admin_client, org_a, org_b):
        # A reopen in org_b must not bleed into org_a's numbers.
        case = self._make_case(org_b)
        _close_case(case, days_ago=2)
        _post_external_comment(case)

        data = admin_client.get(self.URL).json()
        assert data["reopened_last_30d"] == 0
        assert data["median_days_to_reply"] == 0

    def test_no_activity_yields_zeroes(self, admin_client, org_a):
        data = admin_client.get(self.URL).json()
        assert data["reopened_last_30d"] == 0
        assert data["replies_after_window_30d"] == 0
        assert data["median_days_to_reply"] == 0

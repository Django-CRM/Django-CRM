"""`GET /api/<module>/bulk/ids/`: every record a list's filters match."""

from unittest import mock

import pytest

from common.models import Tags
from common.tests.test_bulk_records import MODULES, every_module, make
from leads.models import Lead
from opportunity.models import Opportunity

pytestmark = pytest.mark.django_db

# A query each list narrows to the record named "Findme" with.
SEARCH = {module: {"search": "Findme"} for module in MODULES}


def matching(client, module, query=None):
    response = client.get(f"/api/{module}/bulk/ids/", query or {})
    assert response.status_code == 200, response.content
    return response.json()


@every_module
class TestMatchingIds:
    def test_the_lists_own_filters_decide(self, module, admin_client, org_a):
        found = make(module, org_a, "Findme")
        make(module, org_a, "Other")
        assert matching(admin_client, module)["count"] == 2
        assert matching(admin_client, module, SEARCH[module]) == {
            "count": 1,
            "ids": [str(found.pk)],
        }

    def test_a_record_matched_twice_is_counted_once(
        self, module, admin_client, org_a, admin_profile, user_profile
    ):
        record = make(module, org_a, assignee=admin_profile)
        record.assigned_to.add(user_profile)
        tags = [Tags.objects.create(name=n, org=org_a) for n in ("Hot", "Cold")]
        record.tags.add(*tags)
        query = {
            "tags": [str(tag.pk) for tag in tags],
            "assigned_to": [str(admin_profile.pk), str(user_profile.pk)],
        }
        assert matching(admin_client, module, query) == {
            "count": 1,
            "ids": [str(record.pk)],
        }

    def test_past_the_limit_the_count_is_still_the_whole(
        self, module, admin_client, org_a
    ):
        records = [make(module, org_a, name) for name in ("One", "Two", "Three")]
        with mock.patch("common.bulk.MAX_MATCHING_IDS", 2):
            body = matching(admin_client, module)
        assert body["count"] == 3
        assert len(set(body["ids"])) == 2
        assert set(body["ids"]) < {str(record.pk) for record in records}

    def test_only_records_the_caller_may_open(
        self, module, user_client, admin_client, org_a, org_b, user_profile
    ):
        mine = make(module, org_a, assignee=user_profile)
        hidden = make(module, org_a, "Two")
        make(module, org_b, "Three")
        assert matching(user_client, module) == {"count": 1, "ids": [str(mine.pk)]}
        assert set(matching(admin_client, module)["ids"]) == {
            str(mine.pk),
            str(hidden.pk),
        }

    def test_a_malformed_filter_is_refused_not_ignored(
        self, module, admin_client, org_a
    ):
        """Ignored, it would select the whole list."""
        make(module, org_a)
        response = admin_client.get(f"/api/{module}/bulk/ids/", {"assigned_to": "nope"})
        assert response.status_code == 400

    def test_signing_in_is_required(self, module, unauthenticated_client):
        response = unauthenticated_client.get(f"/api/{module}/bulk/ids/")
        assert response.status_code in (401, 403)


def test_a_converted_lead_is_never_matched_and_open_leaves_out_closed(
    admin_client, org_a
):
    done, closed, working = (make("leads", org_a, n) for n in ("One", "Two", "Three"))
    Lead.objects.filter(pk=done.pk).update(status="converted")
    Lead.objects.filter(pk=closed.pk).update(status="closed")
    assert set(matching(admin_client, "leads")["ids"]) == {
        str(closed.pk),
        str(working.pk),
    }
    assert matching(admin_client, "leads", {"open": "true"})["ids"] == [str(working.pk)]


def test_deals_can_be_narrowed_to_open_ones(admin_client, org_a):
    won, working = make("opportunities", org_a), make("opportunities", org_a, "Two")
    Opportunity.objects.filter(pk=won.pk).update(stage="CLOSED_WON")
    body = matching(admin_client, "opportunities", {"open": "true"})
    assert body["ids"] == [str(working.pk)]


def test_tasks_take_a_repeated_status(admin_client, org_a):
    from tasks.models import Task

    done, new, doing = (make("tasks", org_a, n) for n in ("One", "Two", "Three"))
    Task.objects.filter(pk=done.pk).update(status="Completed")
    Task.objects.filter(pk=doing.pk).update(status="In Progress")
    body = matching(admin_client, "tasks", {"status": ["New", "In Progress"]})
    assert set(body["ids"]) == {str(new.pk), str(doing.pk)}

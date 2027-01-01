"""Who else has a ticket open (`cases.presence_views`)."""

import pytest
from django.core.cache import cache

from cases import presence_views
from cases.models import CaseWatcher


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()
    yield
    cache.clear()


def url(case):
    return f"/api/cases/{case.pk}/viewers/"


def here(client, case, **body):
    response = client.post(url(case), body, format="json")
    assert response.status_code == 200, response.content
    return response.json()["viewers"]


@pytest.fixture
def shared_case(case_a, user_profile):
    case_a.assigned_to.add(user_profile)
    return case_a


@pytest.mark.django_db
class TestViewers:
    def test_each_person_sees_the_other_and_not_themselves(
        self, admin_client, user_client, shared_case, admin_profile, user_profile
    ):
        assert here(admin_client, shared_case) == []
        assert [v["id"] for v in here(user_client, shared_case)] == [
            str(admin_profile.pk)
        ]
        assert [v["id"] for v in here(admin_client, shared_case)] == [
            str(user_profile.pk)
        ]

    def test_shows_who_is_replying_until_they_stop(
        self, admin_client, user_client, shared_case
    ):
        here(user_client, shared_case, replying=True)
        assert here(admin_client, shared_case)[0]["replying"] is True
        here(user_client, shared_case, replying=False)
        assert here(admin_client, shared_case)[0]["replying"] is False

    def test_someone_who_may_only_read_is_never_replying(
        self, admin_client, user_client, case_a, user_profile
    ):
        CaseWatcher.objects.create(case=case_a, profile=user_profile, org=case_a.org)
        here(user_client, case_a, replying=True)
        assert here(admin_client, case_a)[0]["replying"] is False

    def test_uses_the_name_and_falls_back_to_the_email(
        self, admin_client, user_client, shared_case, regular_user
    ):
        regular_user.name = ""
        regular_user.save()
        here(user_client, shared_case)
        assert here(admin_client, shared_case)[0]["name"] == regular_user.email
        regular_user.name = "Ravi"
        regular_user.save()
        here(user_client, shared_case)
        assert here(admin_client, shared_case)[0]["name"] == "Ravi"

    def test_leaving_removes_only_the_person_who_left(
        self, admin_client, user_client, shared_case, admin_profile
    ):
        here(admin_client, shared_case)
        here(user_client, shared_case)
        assert user_client.delete(url(shared_case)).status_code == 204
        assert here(admin_client, shared_case) == []
        assert [v["id"] for v in here(user_client, shared_case)] == [
            str(admin_profile.pk)
        ]

    def test_someone_not_heard_from_lapses(
        self, admin_client, user_client, shared_case, monkeypatch
    ):
        now = [1000.0]
        monkeypatch.setattr(presence_views.time, "time", lambda: now[0])
        # A plain dict for the cache, whose own expiry reads the same clock.
        stored = {}
        monkeypatch.setattr(presence_views.cache, "get", stored.get)
        monkeypatch.setattr(
            presence_views.cache,
            "set",
            lambda key, value, _: stored.update({key: value}),
        )
        here(user_client, shared_case)
        now[0] += presence_views.SECONDS_HERE - 1
        assert len(here(admin_client, shared_case)) == 1
        now[0] += 2
        assert here(admin_client, shared_case) == []

    def test_tickets_do_not_mix(
        self, admin_client, user_client, shared_case, case_b_same_org
    ):
        here(user_client, shared_case)
        assert here(admin_client, case_b_same_org) == []


@pytest.mark.django_db
class TestRefused:
    @pytest.mark.parametrize("method", ["post", "delete"])
    def test_a_ticket_the_caller_cannot_open_is_not_found(
        self, method, user_client, org_b_client, case_a
    ):
        for client in (user_client, org_b_client):
            assert getattr(client, method)(url(case_a)).status_code == 404
        assert cache.get(presence_views._key(case_a)) is None

    def test_signed_out_is_refused(self, unauthenticated_client, case_a):
        assert unauthenticated_client.post(url(case_a)).status_code in (401, 403)

    def test_replying_must_be_true_or_false(self, admin_client, case_a):
        response = admin_client.post(url(case_a), {"replying": "maybe"}, format="json")
        assert response.status_code == 400

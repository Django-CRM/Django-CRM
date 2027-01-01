"""What a limited, stolen or leftover credential must not be able to do."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from common.models import Attachments, MagicLinkToken, PersonalAccessToken, Teams
from common.notifications import create as notify
from leads.models import Lead

pytestmark = pytest.mark.django_db


def _token(profile, *scopes):
    raw, _ = PersonalAccessToken.generate(profile=profile, name="t", scopes=scopes)
    return raw


def _client(raw):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


@pytest.fixture
def lead(org_a):
    return Lead.objects.create(
        first_name="Dana", last_name="B", email="d@x.example", org=org_a
    )


def test_a_switched_off_persons_token_stops(admin_profile):
    client = _client(_token(admin_profile))
    assert client.get("/api/leads/").status_code == 200
    admin_profile.user.is_active = False
    admin_profile.user.save(update_fields=["is_active"])
    assert client.get("/api/leads/").status_code == 403


@pytest.mark.parametrize("path", ["/api/auth/profile/", "/api/leads/"])
def test_two_credentials_are_refused(path, admin_profile, user_b, profile_b):
    session = str(RefreshToken.for_user(user_b).access_token)
    raw = _token(admin_profile)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {session}", HTTP_TOKEN=raw)
    assert client.get(path).status_code == 403
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}", HTTP_TOKEN="another")
    assert client.get(path).status_code == 403


def test_the_same_token_in_both_headers_works(admin_profile):
    raw = _token(admin_profile)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}", HTTP_TOKEN=raw)
    assert client.get("/api/leads/").status_code == 200


def test_a_token_does_not_choose_who_is_in_a_team(
    admin_profile, admin_client, user_profile, org_a
):
    team = Teams.objects.create(name="North", org=org_a)
    members = {"name": "North", "users": [str(user_profile.pk)]}
    client = _client(_token(admin_profile, "teams:write"))
    one = f"/api/teams/{team.pk}/"
    assert (
        client.post(
            "/api/teams/", {**members, "name": "South"}, format="json"
        ).status_code
        == 403
    )
    assert client.put(one, members, format="json").status_code == 403
    assert client.patch(one, members, format="json").status_code == 403
    assert not team.users.exists()
    assert client.patch(one, {"name": "East"}, format="json").status_code == 200
    assert admin_client.put(one, members, format="json").status_code == 200
    assert list(team.users.all()) == [user_profile]


@pytest.mark.parametrize("path", ["/api/leads/intakes/", "/api/cases/mailboxes/"])
def test_a_token_makes_no_key_that_outlives_it(path, admin_profile, admin_client):
    assert _client(_token(admin_profile)).post(path, {}, format="json").status_code == (
        403
    )
    assert admin_client.get(path).status_code == 200


def test_a_file_needs_the_scope_of_its_record(
    admin_profile, org_a, lead, settings, tmp_path
):
    settings.MEDIA_ROOT = str(tmp_path)
    file = Attachments.objects.create(
        org=org_a,
        file_name="f.txt",
        content_type=ContentType.objects.get_for_model(Lead),
        object_id=lead.pk,
        attachment=SimpleUploadedFile("f.txt", b"text"),
        created_by=admin_profile.user,
    )
    url = f"/api/attachments/{file.pk}/download/"
    narrow = _client(_token(admin_profile, "attachments:read"))
    both = _client(_token(admin_profile, "attachments:read", "leads:read"))
    assert narrow.get(url).status_code == 403
    assert both.get(url).status_code == 200


def test_alerts_need_the_scope_of_the_record_they_name(admin_profile, lead):
    notify(admin_profile, "lead.new", entity=lead, entity_name="Dana B")
    notify(admin_profile, "rule.paused")

    def verbs(*scopes):
        client = _client(_token(admin_profile, *scopes))
        body = client.get("/api/notifications/").json()
        assert body["count"] == body["unread_count"] == len(body["results"])
        return {row["verb"] for row in body["results"]}

    assert verbs("notifications:read") == {"rule.paused"}
    assert verbs("notifications:read", "leads:read") == {"rule.paused", "lead.new"}
    assert verbs() == {"rule.paused", "lead.new"}


def test_old_codes_still_count_toward_the_hourly_limit(admin_user):
    client = APIClient()

    def ask(times):
        for _ in range(times):
            cache.clear()
            client.post(
                "/api/auth/magic-link/request/",
                {"email": admin_user.email},
                format="json",
            )

    def age(minutes):
        then = timezone.now() - timedelta(minutes=minutes)
        MagicLinkToken.objects.update(
            created_at=then, expires_at=then + timedelta(minutes=10)
        )
        client.post("/api/auth/magic-link/verify/", {"token": "none"}, format="json")

    ask(6)
    assert MagicLinkToken.objects.count() == 5
    age(11)
    ask(3)
    assert MagicLinkToken.objects.count() == 5
    age(80)
    ask(1)
    assert MagicLinkToken.objects.count() == 1

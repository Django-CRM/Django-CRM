"""Switching an organization off ends its members' sessions, not only its tokens."""

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from common.models import MagicLinkToken, Org, Profile
from common.serializer import OrgAwareRefreshToken


def _switch_off(org):
    Org.objects.filter(pk=org.pk).update(is_active=False)


def _bearer(token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.fixture
def second_org(regular_user):
    org = Org.objects.create(name="Second")
    Profile.objects.create(user=regular_user, org=org, role="USER", is_active=True)
    return org


@pytest.mark.django_db
class TestInactiveOrg:
    def test_a_signed_in_member_loses_access(self, user_client, org_a):
        assert user_client.get("/api/leads/").status_code == 200
        _switch_off(org_a)
        assert user_client.get("/api/leads/").status_code == 403
        assert (
            user_client.post("/api/leads/", {"first_name": "A", "last_name": "B"})
        ).status_code == 403

    def test_a_session_cannot_be_renewed(self, regular_user, user_profile, org_a):
        refresh = OrgAwareRefreshToken.for_user_and_org(
            regular_user, org_a, user_profile
        )
        _switch_off(org_a)
        response = APIClient().post(
            "/api/auth/refresh-token/", {"refresh": str(refresh)}, format="json"
        )
        assert response.status_code == 403
        assert "access" not in response.json()

    def test_a_member_cannot_switch_into_it(self, regular_user, user_profile, org_a):
        client = _bearer(
            OrgAwareRefreshToken.for_user_and_org(regular_user, None).access_token
        )
        body = {"org_id": str(org_a.pk)}
        assert (
            client.post("/api/auth/switch-org/", body, format="json").status_code == 200
        )
        _switch_off(org_a)
        assert (
            client.post("/api/auth/switch-org/", body, format="json").status_code == 403
        )

    def test_it_is_not_offered(self, regular_user, user_profile, org_a, second_org):
        client = _bearer(
            OrgAwareRefreshToken.for_user_and_org(regular_user, None).access_token
        )
        _switch_off(org_a)

        me = client.get("/api/auth/me/").json()["organizations"]
        listed = client.get("/api/org/").json()["profile_org_list"]

        assert [row["id"] for row in me] == [str(second_org.pk)]
        assert [row["org"]["id"] for row in listed] == [str(second_org.pk)]

    def test_a_sign_in_link_does_not_open_it(self, regular_user, user_profile, org_a):
        _switch_off(org_a)
        link = MagicLinkToken.objects.create(
            email=regular_user.email,
            token="t" * 40,
            expires_at=timezone.now() + timezone.timedelta(minutes=10),
        )
        response = APIClient().post(
            "/api/auth/magic-link/verify/", {"token": link.token}, format="json"
        )
        assert response.status_code == 200, response.content
        assert "current_org" not in response.json()
        assert response.json()["user"]["organizations"] == []

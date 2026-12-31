"""An API token manages people's details, never who has access.

A member it added, promoted or switched back on would keep that access after
the token was revoked, as a minted token would (see `common.scopes`).
"""

import pytest
from rest_framework.test import APIClient

from common.models import PersonalAccessToken, Profile, User


def _token_client(profile, scopes):
    raw, _ = PersonalAccessToken.generate(profile=profile, name="t", scopes=scopes)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


@pytest.fixture(
    params=[["users:write", "user:write"], []], ids=["scoped", "unrestricted"]
)
def token_client(request, admin_profile):
    return _token_client(admin_profile, request.param)


@pytest.fixture
def member(org_a):
    user = User.objects.create_user(email="member@test.com", password="x")
    return Profile.objects.create(user=user, org=org_a, role="USER", is_active=True)


def _url(member, tail=""):
    return f"/api/user/{member.user_id}/{tail}"


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["ADMIN", "USER"])
def test_a_token_cannot_add_a_member(token_client, admin_client, org_a, role):
    body = {"email": "new@test.com", "role": role}
    refused = token_client.post("/api/users/", body, format="json")
    assert refused.status_code == 403
    assert "Sign in" in refused.json()["detail"]
    assert not User.objects.filter(email="new@test.com").exists()

    assert admin_client.post("/api/users/", body, format="json").status_code == 201


@pytest.mark.django_db
@pytest.mark.parametrize(
    "change", [{"role": "ADMIN"}, {"has_sales_access": True}], ids=["role", "sales"]
)
def test_a_token_cannot_raise_a_members_access(
    token_client, admin_client, member, change
):
    field, value = next(iter(change.items()))
    refused = token_client.patch(_url(member), change, format="json")
    assert refused.status_code == 403
    member.refresh_from_db()
    assert getattr(member, field) != value

    allowed = admin_client.patch(
        _url(member), {"role": "USER", **change}, format="json"
    )
    assert allowed.status_code == 200, allowed.content
    member.refresh_from_db()
    assert getattr(member, field) == value


@pytest.mark.django_db
def test_a_token_still_edits_a_members_details(token_client, member):
    """Sending the role the member already has is no change."""
    response = token_client.patch(
        _url(member), {"role": "USER", "phone": "+15551234567"}, format="json"
    )
    assert response.status_code == 200, response.content
    member.refresh_from_db()
    assert str(member.phone) == "+15551234567"


@pytest.mark.django_db
def test_a_token_may_switch_a_member_off_but_not_on(token_client, admin_client, member):
    url = _url(member, "status/")
    assert (
        token_client.post(url, {"status": "Inactive"}, format="json").status_code == 200
    )
    assert (
        token_client.post(url, {"status": "Active"}, format="json").status_code == 403
    )
    member.refresh_from_db()
    assert member.is_active is False
    assert (
        admin_client.post(url, {"status": "Active"}, format="json").status_code == 200
    )
    member.refresh_from_db()
    assert member.is_active is True

"""`GET /api/org/` lists every org to a person, and one org to a token."""

import pytest
from rest_framework.test import APIClient

from common.models import Org, PersonalAccessToken, Profile


@pytest.fixture
def other_org(admin_user):
    org = Org.objects.create(name="Elsewhere")
    Profile.objects.create(user=admin_user, org=org, role="USER", is_active=True)
    return org


def _ids(client):
    response = client.get("/api/org/")
    assert response.status_code == 200, response.content
    return {row["org"]["id"] for row in response.json()["profile_org_list"]}


@pytest.mark.django_db
class TestOrgList:
    def test_a_person_sees_every_org_they_belong_to(
        self, admin_client, org_a, other_org
    ):
        assert _ids(admin_client) == {str(org_a.pk), str(other_org.pk)}

    def test_the_org_key_sees_only_its_own(self, admin_profile, org_a, other_org):
        client = APIClient()
        client.credentials(HTTP_TOKEN=org_a.api_key)
        assert _ids(client) == {str(org_a.pk)}

    @pytest.mark.parametrize("scopes", [[], ["org:read"]])
    def test_a_personal_token_sees_only_its_own(
        self, admin_profile, org_a, other_org, scopes
    ):
        raw, _ = PersonalAccessToken.generate(
            profile=admin_profile, name="cli", scopes=scopes
        )
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
        assert _ids(client) == {str(org_a.pk)}

"""What one member, one token or one organization may learn or take from another."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account
from cases.models import Case, TimeEntry
from common.models import Org, PersonalAccessToken, PortalLoginToken
from contacts.models import Contact
from opportunity.models import Opportunity

pytestmark = pytest.mark.django_db

HELP_CENTER = "/api/org/help-center/"
PICKER = "/api/users/get-teams-and-users/"


def _token(profile, *scopes):
    raw, _ = PersonalAccessToken.generate(
        profile=profile, name="cli", scopes=list(scopes)
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


class TestColleagueDetails:
    @pytest.fixture(autouse=True)
    def details(self, admin_profile, user_profile):
        for profile, phone in (
            (admin_profile, "+15550002222"),
            (user_profile, "+15550001111"),
        ):
            profile.phone = phone
            profile.save()
            profile.user.last_login = timezone.now()
            profile.user.save()

    def _rows(self, client):
        rows = client.get(PICKER).json()["profiles"]
        return {row["id"]: row for row in rows}

    def test_a_member_sees_only_their_own(
        self, user_client, admin_profile, user_profile
    ):
        rows = self._rows(user_client)
        other, own = rows[str(admin_profile.id)], rows[str(user_profile.id)]
        assert other["phone"] is None
        assert other["user_details"]["last_login"] is None
        assert other["user_details"]["email"] == admin_profile.user.email
        assert own["phone"] == "+15550001111"
        assert own["user_details"]["last_login"]

    def test_an_admin_sees_everyones(self, admin_client, user_profile):
        row = self._rows(admin_client)[str(user_profile.id)]
        assert row["phone"] == "+15550001111"
        assert row["user_details"]["last_login"]


def test_an_invite_does_not_choose_the_persons_picture(admin_client):
    response = admin_client.post(
        "/api/users/",
        {
            "email": "new@example.com",
            "role": "USER",
            "profile_pic": "https://elsewhere.test/pixel.png",
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    user = get_user_model().objects.get(email="new@example.com")
    assert not user.profile_pic


class TestTokenDeletes:
    @pytest.fixture
    def account(self, org_a, admin_profile):
        account = Account.objects.create(name="Acme", org=org_a)
        case = Case.objects.create(
            name="Printer", status="New", priority="High", account=account, org=org_a
        )
        Opportunity.objects.create(
            name="Deal", stage="PROSPECTING", account=account, org=org_a
        )
        TimeEntry.objects.create(
            org=org_a,
            case=case,
            profile=admin_profile,
            started_at=timezone.now() - timedelta(hours=1),
            ended_at=timezone.now(),
        )
        return account

    def test_it_takes_the_scope_of_everything_that_goes(self, account, admin_profile):
        url = f"/api/accounts/{account.pk}/"
        every = ["accounts:write", "cases:write", "opportunities:write"]
        for scopes in (every[:1], every[:2], every):
            assert _token(admin_profile, *scopes).delete(url).status_code == 403
        assert Case.objects.count() == Opportunity.objects.count() == 1
        client = _token(admin_profile, *every, "time-entries:write")
        assert client.delete(url).status_code == 200
        assert not Case.objects.exists()

    def test_a_bulk_delete_leaves_what_it_may_not_take(self, account, admin_profile):
        empty = Account.objects.create(name="Empty", org=account.org)
        response = _token(admin_profile, "accounts:write").post(
            "/api/accounts/bulk/delete/",
            {"ids": [str(account.pk), str(empty.pk)]},
            format="json",
        )
        assert response.status_code == 200, response.content
        rows = {row["id"]: row["status"] for row in response.json()["results"]}
        assert rows == {str(account.pk): "blocked", str(empty.pk): "deleted"}
        assert Account.objects.get() == account

    def test_an_empty_account_takes_only_its_own(self, org_a, admin_profile):
        account = Account.objects.create(name="Empty", org=org_a)
        client = _token(admin_profile, "accounts:write")
        assert client.delete(f"/api/accounts/{account.pk}/").status_code == 200

    def test_a_session_is_not_limited(self, account, admin_client):
        assert admin_client.delete(f"/api/accounts/{account.pk}/").status_code == 200


class TestHelpCenterAddress:
    def _take(self, client, slug):
        return client.patch(HELP_CENTER, {"help_center_slug": slug}, format="json")

    def test_an_address_given_up_stays_with_its_org(
        self, admin_client, org_b_client, org_a
    ):
        assert self._take(admin_client, "acme").status_code == 200
        assert self._take(admin_client, "acme-help").status_code == 200
        refused = self._take(org_b_client, "ACME")
        assert refused.status_code == 400
        assert "taken" in refused.json()["help_center_slug"][0]
        assert self._take(admin_client, "acme").status_code == 200

    def test_it_outlives_the_org(self, admin_client, org_b_client, org_a):
        self._take(admin_client, "acme")
        Org.objects.filter(pk=org_a.pk).delete()
        assert self._take(org_b_client, "acme").status_code == 400

    def test_one_org_cannot_collect_them(self, admin_client):
        for n in range(10):
            assert self._take(admin_client, f"acme-{n}").status_code == 200
        assert self._take(admin_client, "acme-10").status_code == 400
        assert self._take(admin_client, "acme-3").status_code == 200

    def test_a_free_address_can_be_taken(self, org_b_client):
        assert self._take(org_b_client, "free-one").status_code == 200


class TestPortalSignInTiming:
    """Whether an email is a contact must not show in the work the request does."""

    @pytest.fixture
    def contact(self, org_a):
        return Contact.objects.create(
            org=org_a, first_name="Pat", last_name="Smith", email="pat@example.com"
        )

    def test_the_request_looks_nobody_up(self, org_a, contact):
        with patch("common.tasks.start_portal_login.delay") as queued:
            for email in ("pat@example.com", "nobody@example.com"):
                APIClient().post(
                    f"/api/portal/login/{org_a.id}/request/",
                    {"email": email},
                    format="json",
                )
        assert [call.args[1] for call in queued.call_args_list] == [
            "pat@example.com",
            "nobody@example.com",
        ]
        assert not PortalLoginToken.objects.exists()

    def test_a_wrong_code_costs_the_same_for_anyone(self, org_a, contact):
        PortalLoginToken.objects.create(
            org=org_a,
            contact=contact,
            code_hash="unusable",
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        with patch(
            "common.views.portal_auth_views.check_password", return_value=False
        ) as checked:
            for email in ("pat@example.com", "nobody@example.com"):
                APIClient().post(
                    f"/api/portal/login/{org_a.id}/verify/",
                    {"email": email, "code": "123456"},
                    format="json",
                )
        assert checked.call_count == 2

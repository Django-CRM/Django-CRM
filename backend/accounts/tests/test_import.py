"""Companies from a spreadsheet (`accounts.imports`, `common.record_import`)."""

import csv
import io
import json

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import Account
from common.models import CustomFieldDefinition, Tags, Teams
from common.record_import import date_reader, number
from conftest import rls_org

PREVIEW = "/api/accounts/import/preview/"
COMMIT = "/api/accounts/import/commit/"


@pytest.fixture(autouse=True)
def _no_throttle():
    cache.clear()


def send(client, url, rows, mapping="auto", name="companies.csv"):
    text = io.StringIO()
    csv.writer(text).writerows(rows)
    body = {"file": SimpleUploadedFile(name, text.getvalue().encode())}
    if mapping is not None:
        body["mapping"] = mapping
    return client.post(url, body, format="multipart")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("$1,250.50", "1250.50"),
        ("1.250,50 €", "1250.50"),
        ("₹1,00,000", "100000"),
        ("USD 5000", "5000"),
        ("12,000", "12000"),
        ("12,5", "12.5"),
        ("20%", "20"),
        ("-5", "-5"),
        ("10-50", "10-50"),
        ("about ten", "about ten"),
        ("", ""),
    ],
)
def test_number(raw, expected):
    assert number(raw) == expected


def test_dates_are_read_the_way_the_column_shows():
    day_first = date_reader(["03/04/2026", "25/04/2026"])
    month_first = date_reader(["03/04/2026", "04/25/2026"])
    assert day_first("03/04/2026") == "2026-04-03"
    assert month_first("03/04/2026") == "2026-03-04"


def test_a_date_that_could_be_two_days_is_not_guessed():
    unsure = date_reader(["03/04/2026"])
    assert unsure("03/04/2026") == "03/04/2026"
    assert unsure("05/05/2026") == "2026-05-05"
    # A column that uses both orders says nothing either.
    assert date_reader(["25/04/2026", "04/25/2026"])("03/04/2026") == "03/04/2026"
    assert unsure("2026-12-31 14:05") == "2026-12-31"
    assert unsure("Dec 31, 2026") == "2026-12-31"
    assert unsure("31 December 2026") == "2026-12-31"


@pytest.mark.django_db
class TestCompanyImport:
    def test_a_hubspot_export_goes_in(self, admin_client, org_a, admin_user):
        rows = [
            [
                "Record ID",
                "Company name",
                "Company owner",
                "Phone Number",
                "Company Domain Name",
                "Industry",
                "Number of Employees",
                "Annual Revenue",
                "City",
                "Country/Region",
            ],
            [
                "1",
                "Acme Ltd",
                "Pat Lee",
                "+1 202 555 0100",
                "acme.test",
                "insurance",
                "1,200",
                "$2,500,000.50",
                "Austin",
                "United States",
            ],
        ]
        preview = send(admin_client, PREVIEW, rows)
        assert preview.status_code == 200, preview.json()
        body = preview.json()
        assert body["summary"] == {"total": 1, "valid": 1, "skipped": 0}
        assert body["dropped"] == []
        assert body["valid"][0] == {
            "row": 1,
            "name": "Acme Ltd",
            "email": None,
            "phone": "+1 202 555 0100",
            "city": "Austin",
        }
        # An owner's name is not an email, so nothing guesses it.
        assert body["columns"][2]["field"] is None
        assert not Account.objects.exists()

        response = send(admin_client, COMMIT, rows)
        assert response.status_code == 200, response.json()
        account = Account.objects.get()
        assert response.json()["ids"] == [str(account.id)]
        assert account.org == org_a
        assert account.created_by == admin_user
        assert account.website == "https://acme.test"
        assert account.industry == "INSURANCE"
        assert account.number_of_employees == 1200
        assert str(account.annual_revenue) == "2500000.50"
        assert account.currency == org_a.default_currency
        assert account.country == "US"

    def test_a_value_that_cannot_be_used_is_left_blank(self, admin_client):
        rows = [
            ["Name", "Email", "Industry", "Assigned", "Tags"],
            ["Acme", "not an email", "Space mining", "nobody@x.test", "vip"],
        ]
        mapping = json.dumps(
            {
                "0": "name",
                "1": "email",
                "2": "industry",
                "3": "assigned_emails",
                "4": "tags",
            }
        )
        body = send(admin_client, COMMIT, rows, mapping).json()
        assert body["created"] == 1
        assert {d["field"]: d["count"] for d in body["dropped"]} == {
            "email": 1,
            "industry": 1,
            "assigned_emails": 1,
        }
        account = Account.objects.get()
        assert not account.email
        assert not account.industry
        assert not account.assigned_to.exists()
        assert [t.name for t in account.tags.all()] == ["vip"]

    def test_taken_repeated_and_missing_names_are_skipped(
        self, admin_client, org_a, org_b
    ):
        Account.objects.create(name="Acme", org=org_a)
        with rls_org(org_b):
            Account.objects.create(name="Globex", org=org_b)
        rows = [
            ["Name", "City"],
            ["ACME", "Austin"],
            ["Globex", "Pune"],
            ["globex", "Delhi"],
            ["", "Oslo"],
        ]
        body = send(admin_client, COMMIT, rows).json()
        # Another organization's Globex does not matter here.
        assert body["created"] == 1
        assert [(s["row"], s["kind"]) for s in body["skipped"]] == [
            (1, "duplicate"),
            (3, "duplicate"),
            (4, "row"),
        ]
        assert "row 2" in body["skipped"][1]["message"]
        assert body["skipped"][0]["cells"] == ["ACME", "Austin"]
        assert Account.objects.filter(org=org_a).count() == 2

    def test_nothing_to_import(self, admin_client, org_a):
        Account.objects.create(name="Acme", org=org_a)
        response = send(admin_client, COMMIT, [["Name"], ["Acme"]])
        assert response.status_code == 400
        assert response.json()["created"] == 0
        assert len(response.json()["skipped"]) == 1

    def test_people_teams_and_tags(self, admin_client, org_a, user_profile):
        team = Teams.objects.create(name="Sales", org=org_a)
        Tags.objects.create(name="VIP", slug=Tags.slug_for("VIP"), org=org_a)
        rows = [
            ["Name", "Owner email", "Teams", "Tags"],
            ["Acme", user_profile.user.email.upper(), "sales", "vip;new"],
            ["Globex", user_profile.user.email, "Sales", "new"],
        ]
        mapping = json.dumps(
            {"0": "name", "1": "assigned_emails", "2": "team_names", "3": "tags"}
        )
        body = send(admin_client, COMMIT, rows, mapping).json()
        assert (body["created"], body["dropped"]) == (2, [])
        acme = Account.objects.get(name="Acme")
        assert list(acme.assigned_to.all()) == [user_profile]
        assert list(acme.teams.all()) == [team]
        assert sorted(t.name for t in acme.tags.all()) == ["VIP", "new"]
        assert Tags.objects.filter(org=org_a).count() == 2

    def test_who_may_import(self, admin_client, user_client, user_profile):
        rows = [["Name"], ["Acme"]]
        for url in (PREVIEW, COMMIT):
            assert send(user_client, url, rows).status_code == 403
        assert not Account.objects.exists()
        user_profile.has_sales_access = True
        user_profile.save()
        assert send(user_client, COMMIT, rows).status_code == 200

    def test_signed_out(self, unauthenticated_client):
        response = send(unauthenticated_client, COMMIT, [["Name"], ["Acme"]])
        assert response.status_code in (401, 403)

    @pytest.mark.parametrize(
        ("mapping", "name"),
        [(None, "a.csv"), ('{"0": "created_by"}', "a.csv"), ("auto", "a.pdf")],
    )
    def test_a_bad_request_is_refused(self, admin_client, mapping, name):
        response = send(admin_client, COMMIT, [["Name"], ["Acme"]], mapping, name)
        assert response.status_code == 400
        assert response.json()["message"]
        assert not Account.objects.exists()

    def test_a_required_custom_field_refuses_the_file(self, admin_client, org_a):
        CustomFieldDefinition.objects.create(
            org=org_a,
            target_model="Account",
            key="region",
            label="Region",
            field_type="text",
            is_required=True,
        )
        response = send(admin_client, COMMIT, [["Name"], ["Acme"]])
        assert response.status_code == 400
        assert "region" in response.json()["message"]
        assert not Account.objects.exists()

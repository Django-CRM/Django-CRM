"""Deals from a spreadsheet (`opportunity.imports`)."""

import json
from datetime import date

import pytest
from django.core.cache import cache

from accounts.models import Account
from accounts.tests.test_import import send
from contacts.models import Contact
from opportunity.models import DealPipeline, Opportunity

PREVIEW = "/api/opportunities/import/preview/"
COMMIT = "/api/opportunities/import/commit/"


@pytest.fixture(autouse=True)
def _no_throttle():
    cache.clear()


@pytest.fixture
def seller_client(user_client, user_profile):
    """A member who may import but sees only their own records."""
    user_profile.has_sales_access = True
    user_profile.save()
    return user_client


@pytest.mark.django_db
class TestDealImport:
    def test_a_pipedrive_export_goes_in(self, admin_client, org_a, admin_profile):
        acme = Account.objects.create(name="Acme", org=org_a)
        rows = [
            [
                "Deal - Title",
                "Deal - Organization",
                "Deal - Value",
                "Deal - Currency of Value",
                "Deal - Status",
                "Deal - Expected close date",
            ],
            ["Website", "ACME", "12,000", "EUR", "Open", "2027-02-01"],
            ["Support", "Globex", "900", "EUR", "Won", "2026-11-05"],
            ["Audit", "globex", "50", "EUR", "Lost", "2026-11-06"],
        ]
        headers = [h.replace("Deal - ", "Deal ") for h in rows[0]]
        body = send(admin_client, PREVIEW, [headers, *rows[1:]]).json()
        assert [c["field"] for c in body["columns"]] == [
            "name",
            "account_name",
            "amount",
            "currency",
            "outcome",
            "closed_on",
        ]
        assert body["valid"][1] == {
            "row": 2,
            "name": "Support",
            "company": "Globex",
            "stage": "Closed Won",
            "amount": "900.00",
        }
        # Looking changes nothing.
        assert not Opportunity.objects.exists()
        assert Account.objects.count() == 1

        response = send(admin_client, COMMIT, [headers, *rows[1:]])
        assert response.status_code == 200, response.json()
        assert (response.json()["created"], response.json()["dropped"]) == (3, [])
        website = Opportunity.objects.get(name="Website")
        assert website.account == acme
        assert (str(website.amount), website.currency) == ("12000.00", "EUR")
        assert website.closed_on == date(2027, 2, 1)
        assert website.stage == "PROSPECTING"
        assert website.closed_by is None
        # One new company for the two deals that name it.
        globex = Account.objects.get(name__iexact="globex")
        assert globex.org == org_a
        assert globex.opportunities.count() == 2
        won = Opportunity.objects.get(name="Support")
        assert (won.stage, won.closed_by) == ("CLOSED_WON", admin_profile)
        assert Opportunity.objects.get(name="Audit").stage == "CLOSED_LOST"

    def test_stage_by_name_or_code_in_the_named_pipeline(self, admin_client, org_a):
        DealPipeline.default_for(org_a)
        other = DealPipeline.objects.create(org=org_a, name="Renewals")
        other.seed_stages()
        other.stages.filter(code="PROPOSAL").update(label="Quote sent")
        rows = [
            ["Deal name", "Pipeline", "Stage"],
            ["A", "renewals", "quote sent"],
            ["B", "", "PROPOSAL"],
            ["C", "", "quote sent"],
            ["D", "nowhere", ""],
        ]
        body = send(admin_client, COMMIT, rows).json()
        assert body["created"] == 4
        assert {d["field"]: d["count"] for d in body["dropped"]} == {
            "stage": 1,
            "pipeline": 1,
        }
        a = Opportunity.objects.get(name="A")
        assert (a.pipeline, a.stage) == (other, "PROPOSAL")
        assert Opportunity.objects.get(name="B").stage == "PROPOSAL"
        assert Opportunity.objects.get(name="C").stage == "PROSPECTING"

    def test_a_won_deal_without_amount_or_date_is_skipped(self, admin_client):
        rows = [["Deal name", "Stage"], ["A", "Closed won"]]
        response = send(admin_client, COMMIT, rows)
        assert response.status_code == 400
        assert not Opportunity.objects.exists()

    def test_contacts_are_linked_by_email(self, admin_client, org_a):
        pat = Contact.objects.create(
            first_name="Pat", last_name="Lee", email="pat@acme.test", org=org_a
        )
        rows = [
            ["Deal name", "Contact email"],
            ["A", "PAT@acme.test"],
            ["B", "nobody@acme.test"],
        ]
        body = send(admin_client, COMMIT, rows).json()
        assert body["created"] == 2
        assert body["dropped"] == [{"field": "contact_emails", "count": 1}]
        assert list(Opportunity.objects.get(name="A").contacts.all()) == [pat]

    def test_a_record_the_importer_cannot_open_is_not_linked(
        self, seller_client, org_a, admin_user, user_profile
    ):
        hidden = Account.objects.create(name="Acme", org=org_a, created_by=admin_user)
        Contact.objects.create(
            first_name="Pat",
            last_name="Lee",
            email="pat@acme.test",
            org=org_a,
            created_by=admin_user,
        )
        rows = [
            ["Deal name", "Company", "Contact email"],
            ["A", "Acme", "pat@acme.test"],
        ]
        body = send(seller_client, COMMIT, rows).json()
        assert body["created"] == 1
        assert {d["field"] for d in body["dropped"]} == {
            "account_name",
            "contact_emails",
        }
        deal = Opportunity.objects.get()
        assert deal.account is None
        assert not deal.contacts.exists()

        # The same file links both once the importer may open the company.
        hidden.assigned_to.add(user_profile)
        rows[1][0] = "B"
        send(seller_client, COMMIT, rows)
        assert Opportunity.objects.get(name="B").account == hidden

    def test_the_owner_named_in_the_file_closed_the_deal(
        self, admin_client, user_profile, admin_profile
    ):
        rows = [
            ["Deal name", "Amount", "Close date", "Stage", "Owner"],
            ["A", "10", "2026-11-05", "won", user_profile.user.email],
            ["B", "10", "2026-11-05", "won", ""],
        ]
        mapping = json.dumps(
            {
                "0": "name",
                "1": "amount",
                "2": "closed_on",
                "3": "stage",
                "4": "assigned_emails",
            }
        )
        assert send(admin_client, COMMIT, rows, mapping).json()["created"] == 2
        assert Opportunity.objects.get(name="A").closed_by == user_profile
        assert Opportunity.objects.get(name="B").closed_by == admin_profile

    def test_who_may_import(self, user_client):
        assert send(user_client, COMMIT, [["Deal name"], ["A"]]).status_code == 403
        assert not Opportunity.objects.exists()

    def test_lookups_do_not_grow_with_the_file(
        self, admin_client, org_a, django_assert_max_num_queries
    ):
        rows = [["Deal name", "Company"]]
        rows += [[f"Deal {i}", f"Company {i}"] for i in range(40)]
        with django_assert_max_num_queries(30):
            response = send(admin_client, PREVIEW, rows)
        assert response.json()["summary"]["valid"] == 40

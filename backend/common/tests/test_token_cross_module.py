"""A token scoped to one module cannot use it to read or change another.

An endpoint that acts on a second module's records needs that module's scope
too. One that lists them beside its own leaves out what the token may not read.
Each test pairs the narrow token with one that holds the scope, or a session.
"""

import json
import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account
from cases.models import Case, TimeEntry
from common.models import Activity, Comment, PersonalAccessToken
from common.scopes import required_scopes
from contacts.models import Contact
from invoices.models import Invoice
from leads.models import Lead
from opportunity.models import Opportunity, OpportunityLineItem
from projects.models import Project
from tasks.models import Task

ALL = "*:read"


def _token(profile, *scopes):
    raw, _ = PersonalAccessToken.generate(
        profile=profile, name="cli", scopes=list(scopes)
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


@pytest.fixture
def records(org_a, admin_user, admin_profile):
    today = timezone.localdate()
    account = Account.objects.create(name="Acme", org=org_a)
    contact = Contact.objects.create(
        first_name="Cee", last_name="One", email="cee@example.com", org=org_a
    )
    account.contacts.add(contact)
    deal = Opportunity.objects.create(
        name="Renewal",
        stage="PROSPECTING",
        amount="73123.00",
        account=account,
        org=org_a,
    )
    deal.contacts.add(contact)
    case = Case.objects.create(
        name="Printer", status="New", priority="Urgent", account=account, org=org_a
    )
    case.contacts.add(contact)
    task = Task.objects.create(
        title="Call back",
        status="New",
        priority="High",
        due_date=today,
        account=account,
        org=org_a,
    )
    task.contacts.add(contact)
    for record in (contact, deal, case, task):
        record.assigned_to.add(admin_profile)
    invoice = Invoice.objects.create(
        invoice_title="March",
        status="Sent",
        due_date=today - timedelta(days=2),
        total_amount="8123.00",
        amount_due="8123.00",
        account=account,
        contact=contact,
        client_name="Cee One",
        client_email="cee@example.com",
        opportunity=deal,
        org=org_a,
    )
    project = Project.objects.create(
        name="Rollout", account=account, deal=deal, org=org_a
    )
    now = timezone.now()
    entry = TimeEntry.objects.create(
        case=case,
        profile=admin_profile,
        started_at=now - timedelta(hours=1),
        ended_at=now,
        billable=True,
        org=org_a,
    )
    return {
        "account": account,
        "contact": contact,
        "deal": deal,
        "case": case,
        "task": task,
        "invoice": invoice,
        "project": project,
        "entry": entry,
    }


UID = "0b0f8d5e-3c55-4a5e-9f0e-1f1c5a0c7a11"


@pytest.mark.parametrize(
    ("method", "path", "scope"),
    [
        ("POST", f"/api/invoices/from-opportunity/{UID}/", "opportunities:read"),
        ("POST", "/api/invoices/from-time-entries/", "time-entries:write"),
        ("GET", f"/api/projects/from-deal/{UID}/", "opportunities:read"),
        ("POST", f"/api/projects/{UID}/invoice-amount/", "invoices:write"),
        ("POST", f"/api/projects/{UID}/retainer/bill/", "invoices:write"),
        ("GET", f"/api/projects/{UID}/unbilled/", "time-entries:read"),
        ("GET", f"/api/projects/{UID}/time-entries/", "time-entries:read"),
        ("POST", f"/api/projects/{UID}/time-entries/", "time-entries:write"),
        ("POST", f"/api/projects/{UID}/time-entries/start/", "time-entries:write"),
        ("GET", f"/api/cases/{UID}/time-entries/", "time-entries:read"),
        ("POST", f"/api/cases/{UID}/time-entries/start/", "time-entries:write"),
        ("GET", f"/api/cases/{UID}/time-summary/", "time-entries:read"),
    ],
)
def test_a_path_that_acts_on_a_second_module_needs_its_scope(method, path, scope):
    own = path.split("/")[2]
    action = "read" if method == "GET" else "write"
    assert required_scopes(method, path) == [f"{own}:{action}", scope]


@pytest.mark.parametrize("step", ["preview", "commit"])
def test_a_deals_import_needs_the_companies_and_contacts_it_links(step):
    assert required_scopes("POST", f"/api/opportunities/import/{step}/") == [
        "opportunities:write",
        "accounts:write",
        "contacts:read",
    ]


@pytest.mark.parametrize(
    "path", [f"/api/cases/{UID}/", f"/api/projects/{UID}/", "/api/invoices/"]
)
def test_other_paths_need_only_their_own(path):
    assert len(required_scopes("GET", path)) == 1


@pytest.mark.django_db
class TestActingOnAnotherModule:
    def test_invoicing_a_deal(self, admin_profile, records):
        OpportunityLineItem.objects.create(
            opportunity=records["deal"],
            name="Seats",
            quantity=1,
            unit_price=10,
            org=records["deal"].org,
        )
        # After the line item, whose save writes the deal back.
        Opportunity.objects.filter(pk=records["deal"].pk).update(stage="CLOSED_WON")
        url = f"/api/invoices/from-opportunity/{records['deal'].pk}/"
        refused = _token(admin_profile, "invoices:write").post(url, {}, format="json")
        assert refused.status_code == 403
        assert "opportunities:read" in refused.json()["detail"]
        assert Invoice.objects.count() == 1

        allowed = _token(admin_profile, "invoices:write", "opportunities:read")
        assert allowed.post(url, {}, format="json").status_code == 201

    @pytest.mark.parametrize("verb", ["put", "patch"])
    def test_converting_a_lead(self, admin_profile, org_a, verb):
        lead = Lead.objects.create(
            first_name="Pat", last_name="Lee", email="pat@example.com", org=org_a
        )
        url = f"/api/leads/{lead.pk}/"
        body = {
            "first_name": "Pat",
            "last_name": "Lee",
            "email": "pat@example.com",
            "status": "converted",
        }

        for held in (
            ["leads:write"],
            ["leads:write", "accounts:write", "contacts:write"],
        ):
            refused = getattr(_token(admin_profile, *held), verb)(
                url, body, format="json"
            )
            assert refused.status_code == 403
        lead.refresh_from_db()
        assert lead.status != "converted"
        assert not Account.objects.exists()

        allowed = _token(
            admin_profile,
            "leads:write",
            "accounts:write",
            "contacts:write",
            "opportunities:write",
        )
        response = getattr(allowed, verb)(url, body, format="json")
        assert response.status_code == 200, response.content
        assert Account.objects.count() == 1

    def test_an_ordinary_lead_edit_needs_no_more(self, admin_profile, org_a):
        lead = Lead.objects.create(first_name="Pat", last_name="Lee", org=org_a)
        response = _token(admin_profile, "leads:write").patch(
            f"/api/leads/{lead.pk}/", {"first_name": "Sam"}, format="json"
        )
        assert response.status_code == 200, response.content

    def test_creating_a_converted_lead(self, admin_profile, org_a):
        response = _token(admin_profile, "leads:write").post(
            "/api/leads/",
            {"first_name": "Pat", "last_name": "Lee", "status": "converted"},
            format="json",
        )
        assert response.status_code == 403
        assert not Lead.objects.exists()


@pytest.mark.django_db
class TestListingAnotherModule:
    ACCOUNT_LISTS = {
        "contacts": "contacts:read",
        "opportunity_list": "opportunities:read",
        "cases": "cases:read",
        "tasks": "tasks:read",
        "invoices": "invoices:read",
    }

    def test_account_page_leaves_out_what_the_token_may_not_read(
        self, admin_profile, records
    ):
        url = f"/api/accounts/{records['account'].pk}/"
        body = _token(admin_profile, "accounts:read").get(url).json()
        for name in self.ACCOUNT_LISTS:
            assert body[name] == [], name
        nested = body["account_obj"]
        for name in ("contacts", "cases", "tasks", "opportunities"):
            assert nested[name] == [], name
        assert "73123" not in json.dumps(body)

    @pytest.mark.parametrize(("name", "scope"), ACCOUNT_LISTS.items())
    def test_each_list_follows_its_own_scope(self, admin_profile, records, name, scope):
        url = f"/api/accounts/{records['account'].pk}/"
        body = _token(admin_profile, "accounts:read", scope).get(url).json()
        assert {key for key in self.ACCOUNT_LISTS if body[key]} == {name}

    @pytest.mark.parametrize("scopes", [[], [ALL]])
    def test_a_token_that_reads_everything_sees_it_all(
        self, admin_profile, records, scopes
    ):
        url = f"/api/accounts/{records['account'].pk}/"
        body = _token(admin_profile, *scopes).get(url).json()
        assert all(body[name] for name in self.ACCOUNT_LISTS)

    def test_a_session_and_the_org_key_see_it_all(self, admin_client, records, org_a):
        url = f"/api/accounts/{records['account'].pk}/"
        key = APIClient()
        key.credentials(HTTP_TOKEN=org_a.api_key)
        for client in (admin_client, key):
            body = client.get(url).json()
            assert all(body[name] for name in self.ACCOUNT_LISTS)

    def test_contact_page(self, admin_profile, records):
        url = f"/api/contacts/{records['contact'].pk}/"
        narrow = _token(admin_profile, "contacts:read").get(url).json()
        wide = _token(admin_profile, ALL).get(url).json()
        for name in ("tasks", "opportunities", "cases"):
            assert narrow[name] == [], name
            assert wide[name], name
        assert (narrow["opportunity_count"], wide["opportunity_count"]) == (0, 1)

    def test_member_page(self, admin_profile, admin_user, records, org_a):
        for record in (records["deal"], records["account"], records["contact"]):
            Comment.objects.create(
                content_object=record,
                comment="Private note",
                commented_by=admin_profile,
                org=org_a,
            )
        url = f"/api/user/{admin_user.pk}/"
        narrow = _token(admin_profile, "user:read").get(url).json()["data"]
        wide = _token(admin_profile, ALL).get(url).json()["data"]
        for name in ("opportunity_list", "contacts", "cases", "comments"):
            assert narrow[name] == [], name
            assert wide[name], name
        assert len(wide["comments"]) == 3

    def test_dashboard(self, admin_profile, records):
        narrow = _token(admin_profile, "dashboard:read").get("/api/dashboard/").json()
        wide = _token(admin_profile, ALL).get("/api/dashboard/").json()
        for name in ("accounts_count", "contacts_count", "opportunities_count"):
            assert (narrow[name], wide[name]) == (0, 1), name
        assert narrow["tasks"] == []
        assert wide["tasks"]
        assert narrow["revenue_metrics"]["pipeline_value"] == 0
        assert wide["revenue_metrics"]["pipeline_value"] == 73123

    def test_today(self, admin_profile, records):
        url = "/api/dashboard/today/"
        assert _token(admin_profile, "dashboard:read").get(url).json()["queue"] == []
        assert _token(admin_profile, ALL).get(url).json()["queue"]

    def test_search(self, admin_profile, records):
        def types(*scopes):
            body = _token(admin_profile, *scopes).get("/api/search/?q=ce").json()
            return {hit["type"] for hit in body["results"]}

        Account.objects.filter(pk=records["account"].pk).update(name="Ace")
        assert types("search:read") == set()
        assert types("search:read", "contacts:read") == {"contact"}
        assert {"contact", "account", "deal", "invoice"} <= types(ALL)

    def test_form_pickers(self, admin_profile, records):
        tickets = _token(admin_profile, "cases:read").get("/api/cases/").json()
        assert tickets["accounts_list"] == tickets["contacts_list"] == []
        tasks = _token(admin_profile, "tasks:read").get("/api/tasks/").json()
        assert tasks["accounts_list"] == tasks["contacts_list"] == []
        deals = _token(admin_profile, "opportunities:read").get("/api/opportunities/")
        assert deals.json()["accounts_list"] == deals.json()["contacts_list"] == []
        assert _token(admin_profile, ALL).get("/api/cases/").json()["contacts_list"]

    def test_an_invoice_names_its_deal_without_the_amount(self, admin_profile, records):
        url = f"/api/invoices/{records['invoice'].pk}/"
        narrow = _token(admin_profile, "invoices:read").get(url)
        wide = _token(admin_profile, ALL).get(url)
        assert '"name":"Renewal"' in narrow.content.decode()
        assert "73123" not in narrow.content.decode()
        # Nor does any other reader: the deal's own page says what it is worth.
        assert "73123" not in wide.content.decode()

    def test_a_ticket_still_names_the_records_it_links(self, admin_profile, records):
        url = f"/api/cases/{records['case'].pk}/"
        case = _token(admin_profile, "cases:read").get(url).json()["cases_obj"]
        assert case["account"]["name"] == "Acme"
        assert case["contacts"][0]["email"] == "cee@example.com"
        assert case["time_summary"] is None


@pytest.mark.django_db
class TestActivityFeeds:
    """A feed names records of every module."""

    @pytest.fixture
    def feed(self, org_a, admin_profile, records):
        for kind in ("Lead", "Account", "Case"):
            Activity.objects.create(
                org=org_a,
                user=admin_profile,
                action="CREATE",
                entity_type=kind,
                entity_id=uuid.uuid4(),
                entity_name=f"a {kind}",
            )

    def _kinds(self, client, url):
        return {a["entity_type"] for a in client.get(url).json()["activities"]}

    @pytest.mark.parametrize(
        ("url", "scope"),
        [
            ("/api/activities/?limit=50", "activities:read"),
            ("/api/dashboard/", "dashboard:read"),
        ],
    )
    def test_only_what_the_token_may_read(self, admin_profile, feed, url, scope):
        assert self._kinds(_token(admin_profile, scope), url) == set()
        assert self._kinds(_token(admin_profile, scope, "leads:read"), url) == {"Lead"}
        everything = {"Lead", "Account", "Case"}
        assert everything <= self._kinds(_token(admin_profile, ALL), url)
        assert everything <= self._kinds(_token(admin_profile), url)

    def test_timesheet_names_no_ticket(self, admin_profile, records):
        url = "/api/time-entries/timesheet/"

        def cases(*scopes):
            days = _token(admin_profile, *scopes).get(url).json()["days"]
            return [e["case"] for day in days for e in day["entries"]]

        now = timezone.now()
        TimeEntry.objects.create(
            case=records["case"],
            org=admin_profile.org,
            profile=admin_profile,
            started_at=now - timedelta(minutes=1),
        )
        assert set(map(str, cases("time-entries:read"))) == {"None"}
        named = cases("time-entries:read", "cases:read")
        assert "Printer" in [c["name"] for c in named if c]

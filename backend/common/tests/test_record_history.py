"""Change history: what is written down, credited to whom, and who may read it."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import transaction
from django.utils import timezone

from accounts.models import Account
from automation.models import AutomationRule
from cases.models import Case
from common import history
from common.models import (
    CustomFieldDefinition,
    PersonalAccessToken,
    Profile,
    RecordChange,
    Tags,
    User,
)
from common.rls import ORG_SCOPED_TABLES
from common.testing import _make_authenticated_client
from contacts.models import Contact
from invoices.models import Invoice
from invoices.schedules import start_fresh
from leads.models import Lead, LeadSource
from opportunity.models import Opportunity
from tasks.models import Task

pytestmark = pytest.mark.django_db


def _url(key, record):
    return f"/api/activities/history/{key}/{record.pk}/"


def _changes(record):
    """The record's history, oldest first, as `{field: (old, new)}`."""
    return [
        {name: (c["old"], c["new"]) for name, c in row.changes.items()}
        for row in RecordChange.objects.filter(record_id=record.pk).order_by(
            "created_at"
        )
    ]


@pytest.fixture
def lead(org_a, user_profile):
    lead = Lead.objects.create(
        org=org_a, title="Roof", first_name="Asha", status="assigned"
    )
    lead.assigned_to.add(user_profile)
    RecordChange.objects.all().delete()
    return lead


# ------------------------------------------------------------ what is written


def test_every_listed_field_exists_and_no_secret_is_listed():
    for label, names in history.BUILT_IN_FIELDS.items():
        assert len(names) == len(set(names)), label
        assert not {n for n in names if "token" in n or n in ("org", "created_by")}
    assert "public_token" not in history.BUILT_IN_FIELDS["invoices.Invoice"]
    assert "record_change" in ORG_SCOPED_TABLES


def test_one_request_is_one_change_with_names_and_people(
    org_a, admin_client, admin_profile, user_profile, lead
):
    tag = Tags.objects.create(org=org_a, name="Hot", slug="hot")
    response = admin_client.patch(
        f"/api/leads/{lead.pk}/",
        {
            "title": "Roof repair",
            "status": "in process",
            "assigned_to": [str(admin_profile.pk)],
            "tags": [str(tag.pk)],
        },
        format="json",
    )
    assert response.status_code == 200, response.data

    (row,) = RecordChange.objects.filter(record_id=lead.pk)
    assert (row.object_key, row.actor, row.source) == ("lead", admin_profile, "person")
    assert row.org == org_a
    changed = _changes(lead)[0]
    assert changed["title"] == ("Roof", "Roof repair")
    assert changed["status"] == ("Assigned", "In Process")
    names = [p.user.name or p.user.email for p in (user_profile, admin_profile)]
    assert changed["assigned_to"] == ([names[0]], [names[1]])
    assert changed["tags"] == (None, ["Hot"])


def test_a_save_that_changes_nothing_writes_nothing(admin_client, lead):
    lead.save()
    admin_client.patch(f"/api/leads/{lead.pk}/", {"title": "Roof"}, format="json")
    assert _changes(lead) == []


def test_creating_a_record_is_not_a_change(admin_client):
    response = admin_client.post(
        "/api/leads/", {"title": "New one", "first_name": "Bo"}, format="json"
    )
    assert response.status_code in (200, 201), response.data
    assert not RecordChange.objects.exists()


def test_outside_a_request_the_system_is_credited(org_a, lead):
    lead.title = "Moved"
    lead.save()
    lead.tags.add(Tags.objects.create(org=org_a, name="Hot", slug="hot"))
    assert _changes(lead) == [
        {"title": ("Roof", "Moved")},
        {"tags": (None, ["Hot"])},
    ]
    row = RecordChange.objects.first()
    assert (row.actor, row.source) == (None, "system")


def test_work_rolled_back_leaves_no_history(lead):
    with pytest.raises(RuntimeError), transaction.atomic():
        lead.title = "Never"
        lead.save()
        raise RuntimeError
    assert _changes(lead) == []


def test_a_many_to_many_edited_from_the_other_side_counts(org_a, lead):
    tag = Tags.objects.create(org=org_a, name="Hot", slug="hot")
    tag.lead_tags.add(lead)
    tag.lead_tags.clear()
    assert _changes(lead) == [{"tags": (None, ["Hot"])}, {"tags": (["Hot"], None)}]


def test_amounts_dates_long_text_and_blanks(org_a, lead):
    lead.opportunity_amount = Decimal("1200.50")
    lead.close_date = date(2027, 1, 31)
    lead.description = "x" * 5000
    lead.phone = ""
    lead.save()
    (changed,) = _changes(lead)
    assert changed["opportunity_amount"] == (None, "1200.50")
    assert changed["close_date"] == (None, "2027-01-31")
    assert len(changed["description"][1]) == history.MAX_TEXT
    assert "phone" not in changed


def test_a_deals_stage_a_leads_source_and_links_go_by_their_names(org_a, lead):
    old, new = (Account.objects.create(org=org_a, name=n) for n in ("Acme", "Beta"))
    deal = Opportunity.objects.create(
        org=org_a, name="D", account=old, stage="PROSPECTING"
    )
    deal.account, deal.stage = new, "PROPOSAL"
    deal.save()
    changed = _changes(deal)[0]
    assert changed["account"] == ("Acme", "Beta")
    labels = dict(deal.pipeline.stages.values_list("code", "label"))
    assert changed["stage"] == (labels["PROSPECTING"], labels["PROPOSAL"])

    LeadSource.objects.update_or_create(
        org=org_a, key="expo", defaults={"label": "Trade expo"}
    )
    lead.source = "expo"
    lead.save()
    assert _changes(lead)[-1]["source"] == (None, "Trade expo")


def test_custom_fields_change_one_by_one(org_a, lead):
    lead.custom_fields = {"budget": 5, "note": "a"}
    lead.save()
    lead.custom_fields = {"budget": 7, "note": "a"}
    lead.save()
    assert _changes(lead)[1] == {"custom.budget": (5, 7)}


@pytest.mark.parametrize("name", ["contact", "account", "ticket", "task", "invoice"])
def test_every_object_keeps_its_history(org_a, name):
    account = Account.objects.create(org=org_a, name="Acme")
    make, field, value = {
        "contact": (
            lambda: Contact.objects.create(org=org_a, first_name="A", last_name="B"),
            "title",
            "CEO",
        ),
        "account": (lambda: account, "city", "Pune"),
        "ticket": (
            lambda: Case.objects.create(
                org=org_a, name="Broken", status="New", priority="Low"
            ),
            "priority",
            "High",
        ),
        "task": (
            lambda: Task.objects.create(
                org=org_a, title="Call", status="New", priority="Low"
            ),
            "status",
            "Completed",
        ),
        "invoice": (
            lambda: Invoice.objects.create(
                org=org_a, invoice_title="Work", account=account
            ),
            "invoice_title",
            "More work",
        ),
    }[name]
    record = make()
    RecordChange.objects.all().delete()
    setattr(record, field, value)
    record.save()
    (row,) = RecordChange.objects.filter(record_id=record.pk)
    assert row.object_key == name
    assert row.changes[field]["new"] == value


def test_a_change_no_signal_shows_is_noticed(org_a):
    """A subtask follows its main task's link; an invoice falls overdue."""
    account = Account.objects.create(org=org_a, name="Acme")
    task = Task.objects.create(org=org_a, title="T", status="New", priority="Low")
    with history.tracking([task]):
        Task.objects.filter(pk=task.pk).update(account=account)
    assert _changes(task) == [{"account": (None, "Acme")}]

    invoice = Invoice.objects.create(
        org=org_a,
        invoice_title="Work",
        account=account,
        status="Sent",
        total_amount=10,
        amount_due=10,
        due_date=timezone.localdate() - timedelta(days=3),
    )
    Invoice.objects.filter(pk=invoice.pk).update(status="Sent", amount_due=10)
    start_fresh(org_a)
    assert _changes(invoice)[-1] == {"status": ("Sent", "Overdue")}


def test_deleting_a_record_deletes_its_history(lead):
    lead.title = "Moved"
    lead.save()
    assert RecordChange.objects.exists()
    lead.delete()
    assert not RecordChange.objects.exists()


def test_a_history_that_cannot_be_written_does_not_undo_the_change(
    admin_client, lead, monkeypatch, caplog
):
    def broken(*args):
        raise RuntimeError("no")

    monkeypatch.setattr(history, "_differences", broken)
    response = admin_client.patch(
        f"/api/leads/{lead.pk}/", {"title": "Private title"}, format="json"
    )
    assert response.status_code == 200
    lead.refresh_from_db()
    assert lead.title == "Private title"
    assert "Could not write the change history" in caplog.text
    assert "Private title" not in caplog.text


# ---------------------------------------------------------- where it came from


def test_a_rules_change_stands_apart_from_the_edit_that_set_it_off(
    org_a, admin_client, admin_profile, lead
):
    AutomationRule.objects.create(
        org=org_a,
        name="Warm them up",
        owner=admin_profile,
        object_key="lead",
        is_active=True,
        trigger={"event": "updated", "field": "title"},
        actions=[
            {
                "type": "set_field",
                "target": "record",
                "field": "rating",
                "value": "WARM",
            }
        ],
    )
    admin_client.patch(f"/api/leads/{lead.pk}/", {"title": "Moved"}, format="json")

    first, second = RecordChange.objects.filter(record_id=lead.pk).order_by(
        "created_at"
    )
    assert (first.source, list(first.changes)) == ("person", ["title"])
    assert (second.source, second.source_name) == ("automation", "Warm them up")
    assert second.changes == {"rating": {"old": None, "new": "Warm"}}


def test_a_bulk_edit_and_a_token_say_so(org_a, admin_client, admin_profile, lead):
    response = admin_client.post(
        "/api/leads/bulk/update/",
        {"ids": [str(lead.pk)], "fields": {"status": "in process"}},
        format="json",
    )
    assert response.status_code == 200, response.data
    raw, _ = PersonalAccessToken.generate(admin_profile, "Sync")
    client = _token_client(raw)
    response = client.patch(
        f"/api/leads/{lead.pk}/", {"title": "By token"}, format="json"
    )
    assert response.status_code == 200, response.data
    assert list(
        RecordChange.objects.filter(record_id=lead.pk)
        .order_by("created_at")
        .values_list("source", flat=True)
    ) == ["bulk", "api"]


def _token_client(raw):
    from rest_framework.test import APIClient

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


# ------------------------------------------------------------- reading it back


def test_the_history_reads_newest_first_with_labels_and_types(
    org_a, admin_client, lead
):
    CustomFieldDefinition.objects.create(
        org=org_a,
        target_model="Lead",
        key="tier",
        label="Plan tier",
        field_type="dropdown",
        options=[{"value": "g", "label": "Gold"}],
    )
    lead.close_date = date(2027, 1, 31)
    lead.save()
    lead.custom_fields = {"tier": "g"}
    lead.title = "Moved"
    lead.save()

    body = admin_client.get(_url("lead", lead)).json()

    assert body["next"] is None
    assert [f["label"] for f in body["fields"]] == [
        "Title",
        "Expected Close Date",
        "Plan tier",
    ]
    newest, oldest = body["results"]
    assert (newest["actor"], newest["source"]) == (None, "system")
    assert newest["changes"] == [
        {
            "field": "title",
            "label": "Title",
            "type": "text",
            "old": "Roof",
            "new": "Moved",
        },
        {
            "field": "custom.tier",
            "label": "Plan tier",
            "type": "text",
            "old": None,
            "new": "Gold",
        },
    ]
    assert oldest["changes"][0]["type"] == "date"

    only = admin_client.get(_url("lead", lead), {"field": "custom.tier"}).json()
    assert [r["id"] for r in only["results"]] == [newest["id"]]
    assert only["fields"] == body["fields"]


def test_the_history_comes_in_pages(admin_client, lead):
    for n in range(21):
        lead.title = f"Title {n}"
        lead.save()
    first = admin_client.get(_url("lead", lead)).json()
    assert (len(first["results"]), first["next"]) == (20, 20)
    last = admin_client.get(_url("lead", lead), {"offset": first["next"]}).json()
    assert (len(last["results"]), last["next"]) == (1, None)
    odd = admin_client.get(_url("lead", lead), {"offset": "x"}).json()
    assert odd["results"] == first["results"]


@pytest.mark.parametrize(
    "params, found",
    [
        ({"offset": "9" * 40}, 0),
        ({"offset": "-5"}, 1),
        ({"field": "custom.\x00"}, 0),
        ({"field": "nothing"}, 0),
        ({"field": "title"}, 1),
    ],
)
def test_odd_questions_are_answered(admin_client, lead, params, found):
    lead.title = "Moved"
    lead.save()
    response = admin_client.get(_url("lead", lead), params)
    assert response.status_code == 200
    assert len(response.json()["results"]) == found


def test_whoever_opens_the_record_reads_its_history_and_nobody_else(
    org_a, org_b_client, admin_client, user_client, unauthenticated_client, lead
):
    lead.title = "Moved"
    lead.save()
    outsider = User.objects.create_user(email="out@test.com", password="x")
    profile = Profile.objects.create(user=outsider, org=org_a, role="USER")
    outsider_client = _make_authenticated_client(outsider, org_a, profile)

    url = _url("lead", lead)
    assert len(admin_client.get(url).json()["results"]) == 1
    assert len(user_client.get(url).json()["results"]) == 1
    assert outsider_client.get(url).status_code == 404
    assert org_b_client.get(url).status_code == 404
    assert unauthenticated_client.get(url).status_code in (401, 403)


def test_an_unknown_object_or_record_is_404(admin_client, lead):
    assert admin_client.get(_url("project", lead)).status_code == 404
    assert admin_client.get(_url("nothing", lead)).status_code == 404
    assert admin_client.get(_url("contact", lead)).status_code == 404
    missing = f"/api/activities/history/lead/{uuid.uuid4()}/"
    assert admin_client.get(missing).status_code == 404


def test_an_off_modules_records_and_links_stay_out(org_a, admin_client, lead):
    deal = Opportunity.objects.create(org=org_a, name="Secret deal")
    task = Task.objects.create(org=org_a, title="T", status="New", priority="Low")
    task.opportunity = deal
    task.save()
    task.title = "Moved"
    task.save()
    org_a.modules_off = ["leads", "deals", "pipeline"]
    org_a.save(update_fields=["modules_off"])

    body = admin_client.get(_url("task", task)).json()
    assert [c["field"] for r in body["results"] for c in r["changes"]] == ["title"]
    assert [f["field"] for f in body["fields"]] == ["title"]
    assert admin_client.get(_url("lead", lead)).status_code == 404


@pytest.mark.parametrize(
    "scopes, status",
    [
        (["activities:read"], 403),
        (["leads:read"], 403),
        (["activities:read", "leads:read"], 200),
        ([], 200),
    ],
)
def test_a_token_needs_the_records_scope_too(
    org_a, admin_profile, lead, scopes, status
):
    raw, _ = PersonalAccessToken.generate(admin_profile, "Sync", scopes)
    assert _token_client(raw).get(_url("lead", lead)).status_code == status


# -------------------------------------------------- links the reader may not open


@pytest.fixture
def linked_ticket(org_a, admin_client, user_profile):
    """The member's ticket, put under one they may not open, with a contact of
    theirs and one of somebody else's."""
    ticket = Case.objects.create(org=org_a, name="Child", status="New", priority="Low")
    ticket.assigned_to.add(user_profile)
    parent = Case.objects.create(org=org_a, name="Secret", status="New", priority="Low")
    mine = Contact.objects.create(org=org_a, first_name="Mina", last_name="M")
    mine.assigned_to.add(user_profile)
    other = Contact.objects.create(org=org_a, first_name="Otto", last_name="O")
    RecordChange.objects.all().delete()
    response = admin_client.patch(
        f"/api/cases/{ticket.pk}/",
        {"parent": str(parent.pk), "contacts": [str(mine.pk), str(other.pk)]},
        format="json",
    )
    assert response.status_code == 200, response.data
    return ticket, parent


def _read(client, ticket):
    return {
        change["field"]: change
        for row in client.get(_url("ticket", ticket)).json()["results"]
        for change in row["changes"]
    }


def test_a_link_names_only_what_the_reader_may_open(
    linked_ticket, admin_client, user_client, user_profile
):
    ticket, parent = linked_ticket
    seen = _read(user_client, ticket)
    assert seen["parent"]["new"] == "A record you cannot open"
    assert seen["parent"]["old"] is None
    assert seen["contacts"]["new"] == ["Mina M", "A record you cannot open"]
    assert set(seen["parent"]) == {"field", "label", "type", "old", "new"}

    seen = _read(admin_client, ticket)
    assert seen["parent"]["new"] == "Secret"
    assert seen["contacts"]["new"] == ["Mina M", "Otto O"]

    parent.assigned_to.add(user_profile)
    assert _read(user_client, ticket)["parent"]["new"] == "Secret"


def test_a_change_from_before_ids_were_kept_names_links_to_admins_only(
    linked_ticket, admin_client, user_client
):
    ticket, _parent = linked_ticket
    for row in RecordChange.objects.all():
        row.changes = {
            name: {"old": change["old"], "new": change["new"]}
            for name, change in row.changes.items()
        }
        row.save()
    assert _read(user_client, ticket)["parent"]["new"] == "A record you cannot open"
    assert _read(admin_client, ticket)["parent"]["new"] == "Secret"


def test_people_and_tags_stay_named_for_a_member(lead, admin_client, user_client):
    tag = Tags.objects.create(org=lead.org, name="Hot", slug="hot")
    admin_client.patch(f"/api/leads/{lead.pk}/", {"tags": [str(tag.pk)]}, format="json")
    (row,) = user_client.get(_url("lead", lead)).json()["results"]
    assert row["changes"][0]["new"] == ["Hot"]

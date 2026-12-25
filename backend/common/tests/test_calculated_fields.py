"""Calculated custom fields: who may write one, and that its value stays right."""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Account
from automation.adapters.deals import DealAdapter
from cases.models import Case
from cases.tests.test_reopen import (
    _close_case,
    _reopen_by_email,
    _reopen_by_portal_reply,
)
from common import calculated, recycle_bin
from common.custom_fields import validate_payload
from common.models import CustomFieldDefinition, DeletedRecord
from common.object_registry import BUILT_IN, object_for_key
from common.tasks import recalculate_fields
from common.tests.object_records import make_record
from contacts.models import Contact
from invoices.schedules import start_fresh
from leads.models import Lead
from opportunity.models import Opportunity

URL = "/api/custom-fields/"

pytestmark = pytest.mark.django_db


def _field(org, key, formula="", field_type="number", target="Opportunity", **extra):
    return CustomFieldDefinition.objects.create(
        org=org,
        target_model=target,
        key=key,
        label=key.title(),
        field_type=field_type,
        formula=formula,
        **extra,
    )


def _deal(org, **values):
    return Opportunity.objects.create(
        **{"name": "Roof", "stage": "QUALIFICATION", "org": org, **values}
    )


def _custom(record):
    return type(record).objects.get(pk=record.pk).custom_fields


def _post(client, **body):
    return client.post(
        URL,
        {"target_model": "Opportunity", "key": "weighted", "label": "Weighted", **body},
        format="json",
    )


class TestWritingOne:
    def test_the_formula_decides_the_type(self, admin_client):
        reply = _post(admin_client, formula="{amount} * {probability} / 100")
        assert reply.status_code == 201, reply.data
        assert reply.data["field_type"] == "number"
        assert reply.data["formula"] == "{amount} * {probability} / 100"

    def test_a_plain_field_still_needs_its_type(self, admin_client):
        reply = _post(admin_client)
        assert reply.status_code == 400
        assert "field_type" in reply.data["errors"]

    @pytest.mark.parametrize(
        "formula",
        ["{amount} +", "{nothing_here}", "{amount} + {name}", "{org}", "__import__"],
    )
    def test_a_bad_formula_is_refused_in_words(self, admin_client, formula):
        reply = _post(admin_client, formula=formula)
        assert reply.status_code == 400
        assert reply.data["errors"]["formula"]
        assert not CustomFieldDefinition.objects.exists()

    def test_it_cannot_be_required(self, admin_client):
        reply = _post(admin_client, formula="{amount}", is_required=True)
        assert reply.status_code == 400
        assert "is_required" in reply.data["errors"]

    def test_it_cannot_read_another_calculated_field(self, admin_client, org_a):
        _field(org_a, "double", "{amount} * 2")
        assert _post(admin_client, formula="{double} + 1").status_code == 400

    def test_it_cannot_read_another_orgs_field(self, admin_client, org_b):
        _field(org_b, "hours")
        assert _post(admin_client, formula="{hours} + 1").status_code == 400

    def test_only_so_many_per_record_type(self, admin_client, org_a, monkeypatch):
        monkeypatch.setattr(calculated, "MAX_PER_OBJECT", 1)
        _field(org_a, "double", "{amount} * 2")
        assert _post(admin_client, formula="{amount}").status_code == 400
        assert (
            _post(admin_client, formula="{title}", target_model="Lead").status_code
            == 201
        )

    def test_only_an_admin(self, user_client, org_a):
        assert _post(user_client, formula="{amount}").status_code == 403
        double = _field(org_a, "double", "{amount} * 2")
        reply = user_client.put(
            f"{URL}{double.id}/", {"formula": "{amount}"}, format="json"
        )
        assert reply.status_code == 403
        assert user_client.get(f"{URL}formula-fields/").status_code == 403

    @pytest.mark.parametrize(
        ("body", "status"),
        [
            ({"formula": "{amount} * 3"}, 200),
            ({"label": "Twice"}, 200),
            ({"formula": "{name}"}, 400),
            ({"formula": ""}, 400),
            ({"is_required": True}, 400),
        ],
    )
    def test_changing_one(self, admin_client, org_a, body, status):
        double = _field(org_a, "double", "{amount} * 2")
        reply = admin_client.put(f"{URL}{double.id}/", body, format="json")
        assert reply.status_code == status, reply.data

    def test_a_typed_field_cannot_become_calculated(self, admin_client, org_a):
        hours = _field(org_a, "hours")
        reply = admin_client.put(
            f"{URL}{hours.id}/", {"formula": "{amount}"}, format="json"
        )
        assert reply.status_code == 400

    def test_its_label_can_change_after_a_field_it_reads_is_off(
        self, admin_client, org_a
    ):
        _field(org_a, "hours", is_active=False)
        cost = _field(org_a, "cost", "{hours} * 2")
        body = {"label": "Cost", "formula": "{hours} * 2"}
        reply = admin_client.put(f"{URL}{cost.id}/", body, format="json")
        assert reply.status_code == 200, reply.data

    def test_the_fields_on_offer(self, admin_client, org_a, org_b):
        _field(org_a, "hours")
        _field(org_a, "amount", field_type="text")
        _field(org_a, "off", is_active=False)
        _field(org_a, "double", "{amount} * 2")
        _field(org_b, "theirs")
        reply = admin_client.get(f"{URL}formula-fields/")
        assert reply.status_code == 200
        deal = {
            f["key"]: f
            for f in reply.data["fields"]
            if f["target_model"] == "Opportunity"
        }
        assert deal["amount"]["type"] == "number"
        assert deal["created_at"]["type"] == "date"
        assert deal["hours"]["label"] == "Hours"
        assert not {"off", "double", "theirs", "account", "org"} & set(deal)
        ticket = {
            f["key"]: f for f in reply.data["fields"] if f["target_model"] == "Case"
        }
        assert "Closed" in ticket["status"]["values"]


class TestItsValue:
    @pytest.fixture(autouse=True)
    def weighted(self, org_a):
        return _field(org_a, "weighted", "{amount} * {probability} / 100")

    def test_worked_out_on_create_and_on_save(self, org_a):
        deal = _deal(org_a, amount=Decimal("5000"), probability=40)
        assert _custom(deal) == {"weighted": 2000.0}
        deal.amount = "1000.00"
        deal.save()
        assert _custom(deal) == {"weighted": 400.0}

    def test_blank_when_a_value_is_missing(self, org_a):
        deal = _deal(org_a, amount=Decimal("5000"), probability=40)
        deal.amount = None
        deal.save()
        assert _custom(deal) == {}

    def test_a_save_of_one_column_keeps_a_newer_custom_value(self, org_a):
        _field(org_a, "hours")
        deal = _deal(org_a, amount=Decimal("100"), probability=50)
        stale = Opportunity.objects.get(pk=deal.pk)
        Opportunity.objects.filter(pk=deal.pk).update(
            custom_fields={"hours": 3.0, "weighted": 50.0}
        )
        stale.amount = Decimal("200")
        stale.save(update_fields=["amount"])
        assert _custom(deal) == {"hours": 3.0, "weighted": 100.0}
        assert stale.custom_fields == {"hours": 3.0, "weighted": 100.0}

    def test_a_client_cannot_send_it(self, admin_client, org_a):
        deal = _deal(org_a, amount=Decimal("100"), probability=50)
        reply = admin_client.patch(
            f"/api/opportunities/{deal.id}/",
            {"custom_fields": {"weighted": 999999}},
            format="json",
        )
        assert reply.status_code == 200, reply.data
        assert _custom(deal) == {"weighted": 50.0}

    def test_the_validator_drops_it_and_keeps_what_is_stored(self, org_a):
        assert validate_payload("Opportunity", {"weighted": 9}, org_a) == ({}, {})
        assert validate_payload(
            "Opportunity", {"weighted": 9}, org_a, existing={"weighted": 1.0}
        ) == ({"weighted": 1.0}, {})

    def test_the_list_filters_by_it(self, admin_client, org_a):
        hit = _deal(org_a, amount=Decimal("100"), probability=50)
        _deal(org_a, name="Other", amount=Decimal("10"), probability=50)
        reply = admin_client.get("/api/opportunities/", {"cf_weighted": "50"})
        assert [row["id"] for row in reply.data["opportunities"]] == [str(hit.pk)]

    def test_a_rule_may_read_it_and_not_set_it(self, org_a):
        specs = {
            spec.key: spec
            for spec in DealAdapter(object_for_key(org_a, "deal")).fields(org_a)
        }
        assert specs["custom_fields.weighted"].type == "number"
        assert specs["custom_fields.weighted"].settable is False

    def test_another_orgs_formula_is_not_used(self, org_b):
        assert _deal(org_b, amount=Decimal("100"), probability=50).custom_fields == {}

    def test_a_turned_off_formula_keeps_its_last_value(self, org_a, weighted):
        deal = _deal(org_a, amount=Decimal("100"), probability=50)
        weighted.is_active = False
        weighted.save()
        deal.amount = Decimal("200")
        deal.save()
        assert _custom(deal) == {"weighted": 50.0}


def test_a_formula_reads_a_field_that_was_turned_off(org_a):
    hours = _field(org_a, "hours")
    _field(org_a, "cost", "{hours} * 10")
    deal = _deal(org_a, custom_fields={"hours": 2.0})
    hours.is_active = False
    hours.save()
    deal.save()
    assert _custom(deal) == {"hours": 2.0, "cost": 20.0}


def test_dates_are_the_orgs_own_days(org_a, monkeypatch):
    from datetime import datetime
    from datetime import timezone as tz

    org_a.timezone = "Asia/Kolkata"
    org_a.save()
    _field(org_a, "open_for", "{closed_on} - {created_at}")
    _field(org_a, "chase", "{closed_on} + 7", field_type="date")
    deal = _deal(org_a, closed_on=date(2026, 1, 10))
    # 20:00 UTC on the 1st is already the 2nd in India.
    Opportunity.objects.filter(pk=deal.pk).update(
        created_at=datetime(2026, 1, 1, 20, tzinfo=tz.utc)
    )
    calculated.refresh(Opportunity, [deal.pk], org_a.pk)
    assert _custom(deal) == {"open_for": 8.0, "chase": "2026-01-17"}


def test_an_unticked_box_is_no_and_not_blank(org_a):
    _field(org_a, "signed", field_type="checkbox")
    _field(org_a, "state", 'IF({signed} = FALSE, "Open", "Signed")', field_type="text")
    deal = _deal(org_a)
    assert _custom(deal) == {"state": "Open"}
    deal.custom_fields = {"signed": True}
    deal.save()
    assert _custom(deal)["state"] == "Signed"


def test_an_empty_text_equals_empty_quotes(org_a):
    _field(org_a, "has_no_mail", '{email} = ""', "checkbox", target="Lead")
    assert Lead.objects.create(title="A", org=org_a).custom_fields == {
        "has_no_mail": True
    }


@pytest.mark.parametrize("entry", BUILT_IN, ids=lambda e: e.key)
def test_every_record_type_has_them(org_a, entry):
    kinds = calculated.own_columns(entry.model)
    assert set(kinds.values()) <= {"number", "text", "date", "checkbox"}
    for name in kinds:
        _field(
            org_a,
            f"has_{name}",
            f"ISBLANK({{{name}}})",
            "checkbox",
            entry.custom_field_target,
        )
    stored = _custom(make_record(entry.key, org_a))
    assert set(stored) == {f"has_{name}" for name in kinds}


def test_a_new_formula_reaches_the_records_already_there(org_a, org_b):
    mine = [_deal(org_a, name=f"D{n}", amount=Decimal(n)) for n in range(5)]
    theirs = _deal(org_b, amount=Decimal("9"))
    before = Opportunity.objects.get(pk=mine[1].pk).updated_at
    _field(org_a, "double", "{amount} * 2")
    calculated.recalculate(org_a.pk, "Opportunity", batch=2)
    assert [_custom(deal)["double"] for deal in mine] == [0.0, 2.0, 4.0, 6.0, 8.0]
    assert _custom(theirs) == {}
    assert Opportunity.objects.get(pk=mine[1].pk).updated_at == before


def test_the_task_does_the_same(org_a):
    deal = _deal(org_a, amount=Decimal("4"))
    _field(org_a, "double", "{amount} * 2")
    recalculate_fields(str(org_a.pk), "Opportunity")
    assert _custom(deal) == {"double": 8.0}


class TestWhenItIsQueued:
    @pytest.fixture
    def queued(self, monkeypatch):
        calls = []
        monkeypatch.setattr(calculated, "queue", lambda *args: calls.append(args))
        return calls

    def test_a_new_formula(self, admin_client, org_a, queued):
        _post(admin_client, formula="{amount}")
        assert queued == [(org_a.id, "Opportunity")]

    def test_not_a_plain_field(self, admin_client, queued):
        assert _post(admin_client, field_type="number").status_code == 201
        assert queued == []

    @pytest.mark.parametrize(
        ("active", "body", "times"),
        [
            (True, {"formula": "{amount} * 3"}, 1),
            (True, {"label": "Twice"}, 0),
            (True, {"is_active": False}, 0),
            (False, {"is_active": True}, 1),
        ],
    )
    def test_a_changed_one(self, admin_client, org_a, queued, active, body, times):
        double = _field(org_a, "double", "{amount} * 2", is_active=active)
        reply = admin_client.put(f"{URL}{double.id}/", body, format="json")
        assert reply.status_code == 200
        assert len(queued) == times


def test_an_org_without_formulas_pays_one_query_a_save(org_a):
    deal = _deal(org_a)
    with CaptureQueriesContext(
        connection,
    ) as found:
        deal.save()
    assert sum("custom_field_definition" in q["sql"] for q in found) == 1


def test_erasing_a_person_clears_them_from_joined_text(admin_client, org_a):
    _field(org_a, "line", '"Call " & {phone}', "text", target="Account")
    asha = Contact.objects.create(first_name="Asha", phone="+12025550123", org=org_a)
    firm = Account.objects.create(name="Acme", phone="+12025550123", org=org_a)
    firm.contacts.add(asha)
    assert _custom(firm) == {"line": "Call +12025550123"}
    reply = admin_client.post(
        f"/api/contacts/{asha.pk}/personal-data/", {"confirm": "ERASE"}, format="json"
    )
    assert reply.status_code == 200, reply.content
    assert _custom(firm) == {"line": "Call "}


@pytest.mark.parametrize("reopen", [_reopen_by_portal_reply, _reopen_by_email])
def test_a_ticket_reopened_by_its_customer(org_a, reopen):
    _field(org_a, "state", "{status}", "text", target="Case")
    ticket = Case.objects.create(name="Leak", status="New", org=org_a)
    _close_case(ticket)
    assert _custom(ticket) == {"state": "Closed"}
    reopen(ticket)
    ticket.refresh_from_db()
    assert ticket.status != "Closed"
    assert ticket.custom_fields == {"state": ticket.status}


def test_a_record_back_from_the_bin_has_the_formula_of_now(admin_client, org_a):
    double = _field(org_a, "double", "{amount} * 2")
    deal = _deal(org_a, amount=Decimal("4"))
    assert admin_client.delete(f"/api/opportunities/{deal.pk}/").status_code == 200
    double.formula = "{amount} * 3"
    double.save()
    recycle_bin.restore(DeletedRecord.objects.get(), None)
    assert _custom(deal) == {"double": 12.0}


def test_statuses_that_catch_up_when_invoices_come_back_on(org_a, monkeypatch):
    queued = []
    monkeypatch.setattr(calculated, "queue", lambda *args: queued.append(args))
    start_fresh(org_a)
    assert queued == [
        (org_a.id, target) for target in ("Invoice", "Estimate", "RecurringInvoice")
    ]

"""Validation rules: who may set them, and which saves they refuse.

Each write path is checked both ways, a save that breaks a rule and one that
does not, because a rule that refuses nothing and one that refuses everything
look the same from one side.
"""

from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Account
from automation import engine
from automation.capture import CREATED, Change
from automation.limits import MAX_VALIDATION_RULES
from automation.models import (
    DONE,
    FAILED,
    AutomationRule,
    AutomationRun,
    ValidationRule,
)
from cases.models import Case
from common.models import CustomFieldDefinition
from common.testing import set_modules_off
from conftest import rls_org
from contacts.models import Contact
from leads.intake import IncomingLead, receive_lead
from leads.models import Lead
from opportunity.models import DealPipeline, DealStage, Opportunity
from tasks.models import Task

RULES = "/api/automation/validation-rules/"
MESSAGE = "Add a phone number."
NO_PHONE = [{"field": "phone", "op": "empty", "value": None}]


def _rule(org, key="lead", conditions=NO_PHONE, field="phone", **extra):
    with rls_org(org):
        return ValidationRule.objects.create(
            org=org,
            name="Needs a phone",
            object_key=key,
            conditions=conditions,
            message=extra.pop("message", MESSAGE),
            field=field,
            **extra,
        )


def _body(**changes):
    return {
        "name": "Needs a phone",
        "object_key": "lead",
        "match": "all",
        "conditions": NO_PHONE,
        "message": MESSAGE,
        "field": "phone",
        **changes,
    }


def _make(model, org, **values):
    with rls_org(org):
        return model.objects.create(org=org, **values)


def _lead(org, **values):
    return _make(Lead, org, **{"first_name": "Maria", "status": "assigned", **values})


def _deal(org, **values):
    with rls_org(org):
        pipeline = DealPipeline.default_for(org)
    return _make(
        Opportunity,
        org,
        **{"name": "Renewal", "pipeline": pipeline, "stage": "QUALIFICATION", **values},
    )


def _refused(response, field="phone", message=MESSAGE):
    assert response.status_code == 400, response.content
    body = response.json()
    assert body["code"] == "validation_rule"
    assert body["message"] == message
    assert body["errors"] == {field: [message]}


@pytest.mark.django_db
class TestSettingRules:
    def test_an_admin_creates_changes_and_deletes_one(self, admin_client, org_a):
        made = admin_client.post(RULES, _body(), format="json")
        assert made.status_code == 201, made.content
        assert made.json()["problem"] is None
        url = f"{RULES}{made.json()['id']}/"
        assert admin_client.get(url).json()["message"] == MESSAGE
        assert len(admin_client.get(RULES).json()["results"]) == 1
        changed = admin_client.patch(url, {"is_active": False}, format="json")
        assert changed.json()["is_active"] is False
        assert admin_client.delete(url).status_code == 204
        assert admin_client.get(url).status_code == 404

    def test_a_member_can_do_none_of_it(self, user_client, org_a):
        url = f"{RULES}{_rule(org_a).id}/"
        assert user_client.get(RULES).status_code == 403
        assert user_client.post(RULES, _body(), format="json").status_code == 403
        assert user_client.patch(url, {"name": "x"}, format="json").status_code == 403
        assert user_client.delete(url).status_code == 403

    def test_another_orgs_rule_is_not_found(self, admin_client, org_b):
        url = f"{RULES}{_rule(org_b).id}/"
        assert admin_client.get(RULES).json()["results"] == []
        for answer in (
            admin_client.get(url),
            admin_client.patch(url, {"name": "x"}, format="json"),
            admin_client.delete(url),
        ):
            assert answer.status_code == 404

    @pytest.mark.parametrize(
        ("changes", "path"),
        [
            ({"object_key": "invoice"}, "object_key"),
            ({"object_key": None}, "object_key"),
            ({"match": "some"}, "match"),
            ({"conditions": []}, "conditions"),
            ({"conditions": "phone"}, "conditions"),
            ({"conditions": [{"field": "nope", "op": "empty"}]}, "conditions[0].field"),
            ({"conditions": [{"field": "phone", "op": "gt"}]}, "conditions[0].op"),
            ({"conditions": [{"field": "phone", "op": "was"}]}, "conditions[0].op"),
            ({"conditions": [{"field": "phone", "op": "eq"}]}, "conditions[0].value"),
            (
                {"conditions": [{"field": "assigned_to", "op": "empty"}]},
                "conditions[0].field",
            ),
            ({"field": "nope"}, "field"),
            ({"message": ""}, "message"),
            ({"name": ""}, "name"),
        ],
    )
    def test_a_rule_that_could_not_work_is_refused(self, admin_client, changes, path):
        response = admin_client.post(RULES, _body(**changes), format="json")
        assert response.status_code == 400
        assert path in response.json()["errors"]

    def test_the_kind_of_record_cannot_change(self, admin_client, org_a):
        url = f"{RULES}{_rule(org_a).id}/"
        response = admin_client.patch(url, {"object_key": "contact"}, format="json")
        assert "object_key" in response.json()["errors"]

    def test_the_number_of_rules_is_capped(self, admin_client, org_a):
        with rls_org(org_a):
            ValidationRule.objects.bulk_create(
                ValidationRule(
                    org=org_a, name="n", object_key="lead", conditions=NO_PHONE
                )
                for _ in range(MAX_VALIDATION_RULES)
            )
        assert admin_client.post(RULES, _body(), format="json").status_code == 400
        other = _body(object_key="contact")
        assert admin_client.post(RULES, other, format="json").status_code == 201


@pytest.mark.django_db
class TestForms:
    def test_a_create_is_refused_and_nothing_is_stored(self, admin_client, org_a):
        _rule(org_a)
        body = {"first_name": "Maria", "last_name": "Diaz", "status": "assigned"}
        _refused(admin_client.post("/api/leads/", body, format="json"))
        assert not Lead.objects.filter(org=org_a).exists()
        body["phone"] = "+14155550101"
        assert admin_client.post("/api/leads/", body, format="json").status_code < 300

    def test_an_edit_that_breaks_a_rule_is_refused(self, admin_client, org_a):
        _rule(org_a)
        lead = _lead(org_a, phone="+14155550101")
        url = f"/api/leads/{lead.id}/"
        _refused(admin_client.patch(url, {"phone": ""}, format="json"))
        lead.refresh_from_db()
        assert lead.phone == "+14155550101"

    def test_a_record_from_before_the_rule_can_still_be_edited(
        self, admin_client, org_a
    ):
        lead = _lead(org_a)
        _rule(org_a)
        url = f"/api/leads/{lead.id}/"
        assert (
            admin_client.patch(url, {"city": "Pune"}, format="json").status_code == 200
        )

    @pytest.mark.parametrize("state", ["off", "other_org", "other_object"])
    def test_a_rule_that_does_not_apply_refuses_nothing(
        self, admin_client, org_a, org_b, state
    ):
        _rule(
            org_b if state == "other_org" else org_a,
            key="contact" if state == "other_object" else "lead",
            is_active=state != "off",
        )
        lead = _lead(org_a, phone="+14155550101")
        response = admin_client.patch(
            f"/api/leads/{lead.id}/", {"phone": ""}, format="json"
        )
        assert response.status_code == 200, response.content

    def test_every_broken_rule_is_named(self, admin_client, org_a):
        _rule(org_a)
        _rule(
            org_a,
            conditions=[{"field": "email", "op": "empty", "value": None}],
            field="",
            message="Add an email.",
        )
        body = {"first_name": "Maria", "last_name": "Diaz", "status": "assigned"}
        response = admin_client.post("/api/leads/", body, format="json").json()
        assert response["message"] == f"{MESSAGE} Add an email."
        assert response["errors"] == {
            "phone": [MESSAGE],
            "non_field_errors": ["Add an email."],
        }

    def test_numbers_compare_as_numbers(self, admin_client, org_a):
        big = [{"field": "probability", "op": "gt", "value": "50"}]
        _rule(org_a, "deal", big, "probability", message="At most 50.")
        deal = _deal(org_a, probability=10)
        url = f"/api/opportunities/{deal.id}/"
        ok = admin_client.patch(url, {"probability": 9}, format="json")
        assert ok.status_code == 200, ok.content
        _refused(
            admin_client.patch(url, {"probability": 100}, format="json"),
            "probability",
            "At most 50.",
        )

    def test_a_custom_field_is_named_where_its_form_shows_it(self, admin_client, org_a):
        with rls_org(org_a):
            definition = CustomFieldDefinition.objects.create(
                org=org_a,
                target_model="Lead",
                key="budget",
                label="Budget",
                field_type="number",
            )
        key = "custom_fields.budget"
        rule = _rule(org_a, conditions=[{"field": key, "op": "empty"}], field=key)
        body = {"first_name": "Maria", "last_name": "Diaz", "status": "assigned"}
        response = admin_client.post("/api/leads/", body, format="json")
        assert response.json()["errors"] == {"custom_fields": {"budget": [MESSAGE]}}
        ok = {**body, "custom_fields": {"budget": 5}}
        assert admin_client.post("/api/leads/", ok, format="json").status_code < 300

        # Nobody can fill in a field that is gone, so its rule must let go.
        with rls_org(org_a):
            definition.is_active = False
            definition.save()
        assert admin_client.post("/api/leads/", body, format="json").status_code < 300
        assert admin_client.get(f"{RULES}{rule.id}/").json()["problem"]

    @pytest.mark.parametrize(
        ("model", "values", "url", "key"),
        [
            (Contact, {"first_name": "Ana", "last_name": "B"}, "contacts", "contact"),
            (Account, {"name": "Acme"}, "accounts", "account"),
        ],
    )
    def test_contacts_and_accounts(self, admin_client, org_a, model, values, url, key):
        _rule(org_a, key)
        record = _make(model, org_a, phone="+14155550101", **values)
        path = f"/api/{url}/{record.id}/"
        _refused(admin_client.patch(path, {"phone": ""}, format="json"))
        ok = admin_client.patch(path, {"phone": "+14155550102"}, format="json")
        assert ok.status_code == 200, ok.content

    def test_tickets_and_tasks(self, admin_client, org_a):
        urgent = [{"field": "priority", "op": "eq", "value": "High"}]
        for key, model, values, url, other in (
            ("ticket", Case, {"name": "T", "status": "New"}, "cases", "Normal"),
            ("task", Task, {"title": "T", "status": "New"}, "tasks", "Medium"),
        ):
            _rule(org_a, key, urgent, "priority", message="Not High.")
            record = _make(model, org_a, priority="Low", **values)
            path = f"/api/{url}/{record.id}/"
            _refused(
                admin_client.patch(path, {"priority": "High"}, format="json"),
                "priority",
                "Not High.",
            )
            ok = admin_client.patch(path, {"priority": other}, format="json")
            assert ok.status_code == 200, ok.content


@pytest.mark.django_db
class TestOtherWritePaths:
    def _needs_date(self, org):
        with rls_org(org):
            stage = DealStage.objects.get(
                pipeline=DealPipeline.default_for(org), code="NEGOTIATION"
            )
        _rule(
            org,
            "deal",
            [
                {"field": "stage", "op": "eq", "value": str(stage.pk)},
                {"field": "closed_on", "op": "empty", "value": None},
            ],
            "closed_on",
            message="Add a close date.",
        )

    def test_a_board_move(self, admin_client, org_a):
        self._needs_date(org_a)
        deal = _deal(org_a)
        url = f"/api/opportunities/{deal.id}/move/"
        body = {"column_id": "NEGOTIATION"}
        _refused(
            admin_client.patch(url, body, format="json"),
            "closed_on",
            "Add a close date.",
        )
        deal.refresh_from_db()
        assert deal.stage == "QUALIFICATION"
        with rls_org(org_a):
            Opportunity.objects.filter(pk=deal.pk).update(closed_on=date(2027, 1, 5))
        assert admin_client.patch(url, body, format="json").status_code == 200

    def test_a_bulk_edit_reports_the_refused_ones(self, admin_client, org_a):
        _rule(
            org_a,
            conditions=[
                {"field": "status", "op": "eq", "value": "in process"},
                *NO_PHONE,
            ],
        )
        good, bad = _lead(org_a, phone="+14155550101"), _lead(org_a)
        response = admin_client.post(
            "/api/leads/bulk/update/",
            {
                "ids": [str(good.id), str(bad.id)],
                "fields": {"status": "in process"},
            },
            format="json",
        )
        assert response.status_code == 200, response.content
        rows = {row["id"]: row for row in response.json()["results"]}
        assert rows[str(good.id)]["status"] == "updated"
        assert rows[str(bad.id)]["status"] == "invalid"
        assert rows[str(bad.id)]["detail"] == {"phone": [MESSAGE]}
        bad.refresh_from_db()
        assert bad.status == "assigned"

    @pytest.mark.parametrize(
        ("key", "url", "good", "bad"),
        [
            (
                "lead",
                "leads",
                "first_name,last_name,phone\nAna,B,+14155550101",
                "Ben,C,",
            ),
            (
                "contact",
                "contacts",
                "first_name,last_name,email,phone\nAna,B,a@example.com,+14155550101",
                "Ben,C,b@example.com,",
            ),
        ],
    )
    def test_an_import_names_the_row(self, admin_client, org_a, key, url, good, bad):
        _rule(org_a, key)

        def send(step, text, **extra):
            file = SimpleUploadedFile("f.csv", text.encode(), content_type="text/csv")
            return admin_client.post(
                f"/api/{url}/import/{step}/",
                {"file": file, **extra},
                format="multipart",
            )

        both = f"{good}\n{bad}\n"
        errors = send("preview", both).json()["errors"]
        assert [(e["row"], e["field"], e["message"]) for e in errors] == [
            (2, "phone", MESSAGE)
        ]
        assert send("commit", both).status_code == 400
        # Matching columns skips the row and brings in the rest.
        mapped = send("commit", both, mapping="auto")
        assert mapped.status_code in (200, 201), mapped.content
        assert mapped.json()["created"] == 1
        assert mapped.json()["skipped"][0]["message"] == MESSAGE

    def test_a_ticket_import_names_the_row(self, admin_client, org_a):
        urgent = [{"field": "priority", "op": "eq", "value": "High"}]
        _rule(org_a, "ticket", urgent, "priority", message="Not High.")
        text = "name,status,priority\nOne,New,Low\nTwo,New,High\n"
        file = SimpleUploadedFile("f.csv", text.encode(), content_type="text/csv")
        response = admin_client.post(
            "/api/cases/import/preview/", {"file": file}, format="multipart"
        )
        assert [(e["row"], e["message"]) for e in response.json()["errors"]] == [
            (2, "Not High.")
        ]

    def test_a_line_item_that_breaks_the_deal_is_not_kept(self, admin_client, org_a):
        _rule(
            org_a,
            "deal",
            [{"field": "amount", "op": "gt", "value": 100}],
            "amount",
            message="At most 100.",
        )
        deal = _deal(org_a)
        url = f"/api/opportunities/{deal.id}/line-items/"
        item = {"name": "Seat", "quantity": 1, "unit_price": 500}
        _refused(admin_client.post(url, item, format="json"), "amount", "At most 100.")
        assert deal.line_items.count() == 0
        ok = admin_client.post(url, {**item, "unit_price": 50}, format="json")
        assert ok.status_code == 201, ok.content

    def test_a_conversion_leaves_nothing_behind(self, admin_client, org_a):
        no_site = [{"field": "website", "op": "empty", "value": None}]
        _rule(org_a, "account", no_site, "website", message="Add a website.")
        lead = _lead(org_a, last_name="Diaz", company_name="Acme", email="m@x.com")
        response = admin_client.patch(
            f"/api/leads/{lead.id}/", {"status": "converted"}, format="json"
        )
        _refused(response, "website", "Add a website.")
        lead.refresh_from_db()
        assert lead.status == "assigned"
        assert not Account.objects.filter(org=org_a).exists()

    def test_closing_linked_tickets_names_the_one_refused(self, admin_client, org_a):
        closed_high = [
            {"field": "status", "op": "eq", "value": "Closed"},
            {"field": "priority", "op": "eq", "value": "High"},
        ]
        _rule(org_a, "ticket", closed_high, "status", message="Lower it first.")
        parent = _make(Case, org_a, name="P", status="New", priority="Low")
        child = _make(
            Case, org_a, name="Child", status="New", priority="High", parent=parent
        )
        response = admin_client.post(
            f"/api/cases/{parent.id}/close-with-children/",
            {"cascade": True},
            format="json",
        )
        assert response.status_code == 400, response.content
        assert '"Child"' in response.json()["errors"]
        assert "Lower it first." in response.json()["errors"]
        for ticket in (parent, child):
            ticket.refresh_from_db()
            assert ticket.status == "New"

    @pytest.mark.parametrize("breaks", [True, False])
    def test_an_automation_records_a_failed_run(self, admin_profile, org_a, breaks):
        _rule(org_a, conditions=[{"field": "city", "op": "eq", "value": "Pune"}])
        lead = _lead(org_a)
        with rls_org(org_a):
            AutomationRule.objects.create(
                org=org_a,
                name="City",
                object_key="lead",
                trigger={"event": "created", "field": None, "to": None},
                actions=[
                    {
                        "type": "set_field",
                        "target": "record",
                        "field": "city",
                        "value": "Pune" if breaks else "Delhi",
                    }
                ],
                is_active=True,
                owner=admin_profile,
            )
            engine.process([Change(org_a.id, "lead", lead.id, CREATED, {})])
            run = AutomationRun.objects.get(org=org_a)
        assert run.status == (FAILED if breaks else DONE)
        assert (MESSAGE in str(run.steps)) is breaks
        lead.refresh_from_db()
        assert lead.city == (None if breaks else "Delhi")


@pytest.mark.django_db
class TestNeverRefused:
    def test_an_enquiry_is_kept(self, org_a):
        _rule(org_a)
        with rls_org(org_a):
            receive_lead(
                org_a,
                IncomingLead(values={"first_name": "Zoe"}, custom_fields={}, source=""),
            )
            assert Lead.objects.filter(org=org_a, first_name="Zoe").exists()

    def test_a_merge(self, admin_client, org_a):
        keeper, loser = _lead(org_a), _lead(org_a, phone="+14155550101")
        _rule(org_a, conditions=[{"field": "phone", "op": "not_empty"}])
        response = admin_client.post(
            f"/api/leads/{keeper.id}/merge/",
            {"merge_id": str(loser.id)},
            format="json",
        )
        assert response.status_code == 200, response.content
        keeper.refresh_from_db()
        assert keeper.phone

    def test_erasing_a_person(self, admin_client, org_a):
        contact = _make(
            Contact, org_a, first_name="Ana", last_name="B", email="a@example.com"
        )
        _make(Account, org_a, name="Ana B", email="a@example.com")
        no_email = [{"field": "email", "op": "empty", "value": None}]
        _rule(org_a, "account", no_email, "email")
        _rule(org_a, "contact", no_email, "email")
        response = admin_client.post(
            f"/api/contacts/{contact.id}/personal-data/",
            {"confirm": "ERASE"},
            format="json",
        )
        assert response.status_code == 200, response.content

    def test_a_save_outside_any_request(self, org_a):
        _rule(org_a)
        assert _lead(org_a).pk

    def test_a_module_that_is_off(self, admin_client, org_a):
        rule = _rule(org_a, "deal", [{"field": "name", "op": "not_empty"}], "name")
        set_modules_off(org_a, "deals")
        assert admin_client.get(f"{RULES}{rule.id}/").json()["problem"]


@pytest.mark.django_db
def test_an_import_reads_the_rules_once(admin_client, org_a):

    _rule(org_a)
    rows = "\n".join(f"P{i},Q,+1415555{i:04d}" for i in range(20))
    file = SimpleUploadedFile("f.csv", f"first_name,last_name,phone\n{rows}\n".encode())
    with CaptureQueriesContext(connection) as queries:
        response = admin_client.post(
            "/api/leads/import/commit/", {"file": file}, format="multipart"
        )
    assert response.json()["created"] == 20
    reads = [q for q in queries.captured_queries if '"validation_rule"' in q["sql"]]
    assert len(reads) == 1

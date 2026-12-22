"""Bulk update and bulk delete on leads, contacts, accounts, deals and tasks."""

import uuid
from datetime import date

import pytest
from django.utils import timezone

from accounts.models import Account
from common.bulk import MAX_BULK_IDS
from common.models import Activity, Notification, Tags, Teams
from conftest import rls_org
from contacts.models import Contact
from invoices.models import Invoice
from leads.models import Lead
from opportunity.models import Opportunity
from tasks.models import Task

pytestmark = pytest.mark.django_db

MODULES = {
    "leads": (Lead, "Lead", lambda n: {"first_name": n, "status": "assigned"}),
    "contacts": (Contact, "Contact", lambda n: {"first_name": n, "last_name": "X"}),
    "accounts": (Account, "Account", lambda n: {"name": n}),
    "opportunities": (Opportunity, "Opportunity", lambda n: {"name": n}),
    "tasks": (
        Task,
        "Task",
        lambda n: {"title": n, "status": "New", "priority": "Low"},
    ),
}
every_module = pytest.mark.parametrize("module", MODULES)
# The field each module can move besides owner, tags and team, and a valid value.
MOVES = {
    "leads": ("status", "in process"),
    "opportunities": ("stage", "QUALIFICATION"),
    "tasks": ("status", "In Progress"),
}


def make(module, org, name="One", *, creator=None, assignee=None):
    model, _, fields = MODULES[module]
    with rls_org(org):
        record = model.objects.create(org=org, **fields(name))
        if creator is not None:
            model.objects.filter(pk=record.pk).update(created_by=creator)
        if assignee is not None:
            record.assigned_to.add(assignee)
    record.refresh_from_db()
    return record


def update(client, module, records, **fields):
    return client.post(
        f"/api/{module}/bulk/update/",
        {"ids": [str(getattr(r, "pk", r)) for r in records], "fields": fields},
        content_type="application/json",
    )


def delete(client, module, records):
    return client.post(
        f"/api/{module}/bulk/delete/",
        {"ids": [str(getattr(r, "pk", r)) for r in records]},
        content_type="application/json",
    )


def outcomes(response):
    return {row["id"]: row["status"] for row in response.json()["results"]}


@pytest.fixture
def tag(org_a):
    return Tags.objects.create(name="Hot", org=org_a)


@pytest.fixture
def other_tag(org_a):
    return Tags.objects.create(name="Cold", org=org_a)


@pytest.fixture
def team(org_a):
    return Teams.objects.create(name="North", org=org_a)


@every_module
class TestBulkUpdate:
    def test_the_owner_replaces_whoever_was_assigned(
        self, module, admin_client, org_a, admin_profile, user_profile
    ):
        one = make(module, org_a, assignee=admin_profile)
        two = make(module, org_a, "Two")
        response = update(
            admin_client, module, [one, two], assigned_to=[str(user_profile.pk)]
        )
        assert response.status_code == 200, response.content
        assert response.json()["updated"] == 2
        assert outcomes(response) == {str(one.pk): "updated", str(two.pk): "updated"}
        assert list(one.assigned_to.all()) == [user_profile]
        assert list(two.assigned_to.all()) == [user_profile]

    def test_tags_are_added_and_removed_without_touching_the_others(
        self, module, admin_client, org_a, tag, other_tag
    ):
        kept = Tags.objects.create(name="Archived", org=org_a, is_active=False)
        record = make(module, org_a)
        record.tags.add(kept, other_tag)
        response = update(
            admin_client,
            module,
            [record],
            add_tags=[str(tag.pk)],
            remove_tags=[str(other_tag.pk)],
        )
        assert response.json()["updated"] == 1
        assert set(record.tags.all()) == {kept, tag}

    def test_a_team_is_added_beside_the_ones_already_there(
        self, module, admin_client, org_a, team
    ):
        first = Teams.objects.create(name="South", org=org_a)
        record = make(module, org_a)
        record.teams.add(first)
        assert (
            update(admin_client, module, [record], add_teams=[str(team.pk)]).status_code
            == 200
        )
        assert set(record.teams.all()) == {first, team}

    def test_each_change_is_in_the_records_history(
        self, module, admin_client, admin_profile, org_a, tag
    ):
        records = [make(module, org_a), make(module, org_a, "Two")]
        Activity.objects.all().delete()
        update(admin_client, module, records, add_tags=[str(tag.pk)])
        rows = Activity.objects.filter(action="UPDATE", user=admin_profile)
        assert {row.entity_id for row in rows} == {r.pk for r in records}

    def test_an_assignee_may_edit_and_a_hidden_record_is_not_mentioned(
        self, module, user_client, org_a, user_profile, tag
    ):
        mine = make(module, org_a, assignee=user_profile)
        hidden = make(module, org_a, "Two")
        response = update(
            user_client, module, [mine, hidden, uuid.uuid4()], add_tags=[str(tag.pk)]
        )
        assert outcomes(response) == {str(mine.pk): "updated"}
        assert list(mine.tags.all()) == [tag]
        assert not hidden.tags.exists()

    def test_another_orgs_record_is_not_mentioned_or_changed(
        self, module, admin_client, org_b, tag
    ):
        foreign = make(module, org_b)
        response = update(admin_client, module, [foreign], add_tags=[str(tag.pk)])
        assert response.json() == {"error": False, "updated": 0, "results": []}
        with rls_org(org_b):
            assert not foreign.tags.exists()

    def test_signing_in_is_required(self, module, unauthenticated_client, org_a, tag):
        record = make(module, org_a)
        for response in (
            update(unauthenticated_client, module, [record], add_tags=[str(tag.pk)]),
            delete(unauthenticated_client, module, [record]),
        ):
            assert response.status_code in (401, 403)
        assert MODULES[module][0].objects.filter(pk=record.pk).exists()

    def test_a_person_tag_or_team_from_elsewhere_refuses_the_whole_batch(
        self, module, admin_client, org_a, org_b, admin_profile, profile_b
    ):
        """Dropping the id would leave every selected record with no owner."""
        with rls_org(org_b):
            foreign_tag = Tags.objects.create(name="Theirs", org=org_b)
            foreign_team = Teams.objects.create(name="Theirs", org=org_b)
        record = make(module, org_a, assignee=admin_profile)
        for fields in (
            {"assigned_to": [str(profile_b.pk)]},
            {"add_tags": [str(foreign_tag.pk)]},
            {"remove_tags": [str(foreign_tag.pk)]},
            {"add_teams": [str(foreign_team.pk)]},
        ):
            response = update(admin_client, module, [record], **fields)
            assert response.status_code == 400, fields
            assert isinstance(response.json()["errors"], str)
        assert list(record.assigned_to.all()) == [admin_profile]

    def test_an_inactive_person_cannot_be_assigned(
        self, module, admin_client, org_a, user_profile
    ):
        user_profile.is_active = False
        user_profile.save()
        record = make(module, org_a)
        response = update(
            admin_client, module, [record], assigned_to=[str(user_profile.pk)]
        )
        assert response.status_code == 400

    def test_malformed_bodies_are_refused(self, module, admin_client, org_a, tag):
        record = make(module, org_a)
        good = {"add_tags": [str(tag.pk)]}
        ids = [str(record.pk)]
        for body in (
            {},
            [],
            {"ids": ids},
            {"ids": ids, "fields": {}},
            {"ids": ids, "fields": "status"},
            {"ids": ids, "fields": {"created_by": "x"}},
            {"ids": ids, "fields": {**good, "org": "x"}},
            {"ids": ids, "fields": {"assigned_to": []}},
            {"ids": ids, "fields": {"assigned_to": ["nope"]}},
            {"ids": ids, "fields": {"add_tags": {"id": 1}}},
            {"ids": [], "fields": good},
            {"ids": "nope", "fields": good},
            {"ids": ["nope"], "fields": good},
            {"ids": [str(uuid.uuid4())] * (MAX_BULK_IDS + 1), "fields": good},
        ):
            response = admin_client.post(
                f"/api/{module}/bulk/update/", body, content_type="application/json"
            )
            assert response.status_code == 400, body
            assert isinstance(response.json()["errors"], str), body
        assert not record.tags.exists()

    def test_a_malformed_id_beside_a_good_one_is_skipped(
        self, module, admin_client, org_a, tag
    ):
        record = make(module, org_a)
        response = update(
            admin_client, module, ["nope", record], add_tags=[str(tag.pk)]
        )
        assert outcomes(response) == {str(record.pk): "updated"}


@every_module
class TestBulkDelete:
    def test_the_creator_deletes_and_an_assignee_is_refused(
        self, module, user_client, regular_user, user_profile, org_a
    ):
        mine = make(module, org_a, creator=regular_user)
        assigned = make(module, org_a, "Two", assignee=user_profile)
        hidden = make(module, org_a, "Three")
        response = delete(user_client, module, [mine, assigned, hidden])
        assert response.status_code == 200, response.content
        assert response.json()["deleted"] == 1
        assert outcomes(response) == {
            str(mine.pk): "deleted",
            str(assigned.pk): "no_access",
        }
        left = MODULES[module][0].objects.filter(org=org_a)
        assert {r.pk for r in left} == {assigned.pk, hidden.pk}

    def test_an_admin_deletes_and_the_history_says_so(
        self, module, admin_client, admin_profile, org_a, org_b
    ):
        one, two = make(module, org_a), make(module, org_a, "Two")
        foreign = make(module, org_b)
        response = delete(admin_client, module, [one, two, foreign])
        assert response.json()["deleted"] == 2
        assert str(foreign.pk) not in outcomes(response)
        rows = Activity.objects.filter(
            action="DELETE", entity_type=MODULES[module][1], user=admin_profile
        )
        assert {row.entity_id for row in rows} == {one.pk, two.pk}
        with rls_org(org_b):
            assert MODULES[module][0].objects.filter(pk=foreign.pk).exists()

    def test_malformed_bodies_are_refused(self, module, admin_client):
        for body in (
            {},
            [],
            {"ids": []},
            {"ids": "nope"},
            {"ids": ["nope"]},
            {"ids": [str(uuid.uuid4())] * (MAX_BULK_IDS + 1)},
        ):
            response = admin_client.post(
                f"/api/{module}/bulk/delete/", body, content_type="application/json"
            )
            assert response.status_code == 400, body


@pytest.mark.parametrize("module", MOVES)
class TestStatusAndStage:
    def test_moves_every_record(self, module, admin_client, org_a):
        field, value = MOVES[module]
        records = [make(module, org_a), make(module, org_a, "Two")]
        response = update(admin_client, module, records, **{field: value})
        assert response.json()["updated"] == 2, response.content
        for record in records:
            record.refresh_from_db()
            assert getattr(record, field) == value


@pytest.mark.parametrize("module", ["contacts", "accounts"])
def test_contacts_and_accounts_have_no_status_to_set(module, admin_client, org_a):
    response = update(admin_client, module, [make(module, org_a)], status="closed")
    assert response.status_code == 400


class TestLeads:
    def test_bulk_never_converts(self, admin_client, org_a):
        lead = make("leads", org_a)
        response = update(admin_client, "leads", [lead], status="converted")
        assert response.status_code == 400
        assert not Account.objects.exists()

    def test_a_converted_lead_is_reported_and_the_rest_go_through(
        self, admin_client, org_a, tag
    ):
        done, open_lead = make("leads", org_a), make("leads", org_a, "Two")
        Lead.objects.filter(pk=done.pk).update(status="converted")
        response = update(
            admin_client,
            "leads",
            [done, open_lead],
            status="closed",
            add_tags=[str(tag.pk)],
        )
        rows = {row["id"]: row for row in response.json()["results"]}
        assert rows[str(done.pk)]["status"] == "invalid"
        assert "status" in rows[str(done.pk)]["detail"]
        assert rows[str(open_lead.pk)] == {"id": str(open_lead.pk), "status": "updated"}
        assert not done.tags.exists()

    def test_a_bulk_assignment_writes_no_alert_per_lead(
        self, admin_client, org_a, user_profile
    ):
        update(
            admin_client,
            "leads",
            [make("leads", org_a)],
            assigned_to=[str(user_profile.pk)],
        )
        assert not Notification.objects.filter(verb="lead.assigned").exists()


class TestDeals:
    def test_closing_needs_what_a_single_close_needs(
        self, admin_client, admin_profile, org_a
    ):
        ready, bare = make("opportunities", org_a), make("opportunities", org_a, "Two")
        Opportunity.objects.filter(pk=ready.pk).update(amount=500)
        response = update(
            admin_client,
            "opportunities",
            [ready, bare],
            stage="CLOSED_WON",
            closed_on="2026-12-01",
        )
        assert outcomes(response) == {str(ready.pk): "updated", str(bare.pk): "invalid"}
        ready.refresh_from_db()
        bare.refresh_from_db()
        assert ready.closed_on == date(2026, 12, 1)
        assert ready.closed_by == admin_profile
        assert bare.stage != "CLOSED_WON"

    def test_a_close_with_no_date_keeps_the_deals_own_or_dates_it_today(
        self, admin_client, org_a
    ):
        dated, undated = make("opportunities", org_a), make("opportunities", org_a, "2")
        Opportunity.objects.filter(pk=dated.pk).update(closed_on=date(2026, 3, 1))
        response = update(
            admin_client, "opportunities", [dated, undated], stage="CLOSED_LOST"
        )
        assert response.json()["updated"] == 2
        dated.refresh_from_db()
        undated.refresh_from_db()
        assert dated.closed_on == date(2026, 3, 1)
        assert undated.closed_on == timezone.localdate()

    def test_reopening_clears_who_closed_it(self, admin_client, admin_profile, org_a):
        deal = make("opportunities", org_a)
        update(admin_client, "opportunities", [deal], stage="CLOSED_LOST")
        deal.refresh_from_db()
        assert deal.closed_by == admin_profile
        update(admin_client, "opportunities", [deal], stage="QUALIFICATION")
        deal.refresh_from_db()
        assert deal.closed_by is None

    def test_a_stage_the_pipeline_lacks_is_invalid(self, admin_client, org_a):
        response = update(
            admin_client, "opportunities", [make("opportunities", org_a)], stage="NOPE"
        )
        assert response.json()["results"][0]["status"] == "invalid"

    def test_a_date_alone_is_refused(self, admin_client, org_a):
        response = update(
            admin_client,
            "opportunities",
            [make("opportunities", org_a)],
            closed_on="2026-12-01",
        )
        assert response.status_code == 400
        assert "stage" in response.json()["errors"]


def test_an_account_with_invoices_is_blocked_and_the_rest_deleted(admin_client, org_a):
    billed, free = make("accounts", org_a), make("accounts", org_a, "Two")
    Invoice.objects.create(
        invoice_title="Work", account=billed, client_name="C", org=org_a
    )
    response = delete(admin_client, "accounts", [billed, free])
    rows = {row["id"]: row for row in response.json()["results"]}
    assert rows[str(billed.pk)]["status"] == "blocked"
    assert "invoices" in rows[str(billed.pk)]["detail"]
    assert rows[str(free.pk)]["status"] == "deleted"
    assert list(Account.objects.filter(org=org_a)) == [billed]


def test_rules_run_for_each_record(admin_client, admin_profile, org_a):
    from automation.models import AutomationRule, AutomationRun

    AutomationRule.objects.create(
        org=org_a,
        name="Closed leads",
        object_key="lead",
        trigger={"event": "updated", "field": "status", "to": "closed"},
        actions=[
            {
                "type": "create_task",
                "title": "Look back",
                "due_in_days": 1,
                "priority": "Low",
                "assign_to": "owner",
                "person": None,
            }
        ],
        is_active=True,
        owner=admin_profile,
    )
    leads = [make("leads", org_a), make("leads", org_a, "Two")]
    update(admin_client, "leads", leads, status="closed")
    assert AutomationRun.objects.filter(org=org_a).count() == 2

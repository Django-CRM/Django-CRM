"""Rules that wait before acting: held on a change, run later if still true."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from automation import engine
from automation.capture import Change
from automation.engine import process, run_due
from automation.limits import MAX_DEPTH, MAX_WAIT_HOURS
from automation.models import (
    DONE,
    FAILED,
    AutomationRule,
    AutomationRun,
    AutomationWait,
)
from automation.tasks import run_waiting_rules
from conftest import rls_org
from opportunity.models import DealPipeline, Opportunity
from tasks.models import Task

RULES = "/api/automation/rules/"
TO_CALL = {"event": "updated", "field": "lead_source", "to": "call"}
CREATED = {"event": "created", "field": None, "to": None}
FOLLOW_UP = {
    "type": "create_task",
    "title": "Follow up {name}",
    "due_in_days": None,
    "priority": "Medium",
    "assign_to": "owner",
    "person": None,
}


@pytest.fixture(autouse=True)
def fresh_cache():
    cache.clear()


def _rule(org, owner, *, wait=72, trigger=TO_CALL, conditions=(), **fields):
    values = {
        "name": "Chase",
        "object_key": "deal",
        "trigger": dict(trigger),
        "conditions": list(conditions),
        "actions": [dict(FOLLOW_UP)],
        "owner": owner,
        "is_active": True,
        "wait_hours": wait,
        "switched_on_at": timezone.now(),
        **fields,
    }
    return AutomationRule.objects.create(org=org, **values)


def _deal(org, name="Acme", source="call", **values):
    return Opportunity.objects.create(
        org=org,
        name=name,
        pipeline=DealPipeline.default_for(org),
        stage="QUALIFICATION",
        lead_source=source,
        **values,
    )


def _enters(deal, field="lead_source", old="email", new="call"):
    process([Change(deal.org_id, "deal", deal.pk, "updated", {field: (old, new)})])


def _time_passes(hours=100):
    for wait in AutomationWait.objects.all():
        wait.due_at -= timedelta(hours=hours)
        wait.save(update_fields=["due_at"])


@pytest.mark.django_db
class TestHolding:
    def test_a_match_waits_and_does_nothing_yet(self, org_a, admin_profile):
        rule, deal = _rule(org_a, admin_profile), _deal(org_a)
        _enters(deal)
        wait = AutomationWait.objects.get()
        assert (wait.rule_id, wait.record_id) == (rule.pk, deal.pk)
        left = wait.due_at - timezone.now()
        assert timedelta(hours=71) < left <= timedelta(hours=72)
        assert run_due(org_a) == 0
        assert not Task.objects.exists() and not AutomationRun.objects.exists()

    def test_a_change_that_does_not_match_waits_for_nothing(self, org_a, admin_profile):
        condition = {"field": "name", "op": "eq", "value": "Other"}
        _rule(org_a, admin_profile, conditions=[condition])
        _enters(_deal(org_a))
        assert not AutomationWait.objects.exists()

    def test_set_off_again_it_starts_over(self, org_a, admin_profile):
        _rule(org_a, admin_profile)
        deal = _deal(org_a)
        _enters(deal)
        _time_passes(hours=70)
        _enters(deal)
        assert AutomationWait.objects.get().due_at > timezone.now() + timedelta(
            hours=71
        )

    def test_a_matching_rule_that_stops_the_list_still_stops_it(
        self, org_a, admin_profile
    ):
        _rule(org_a, admin_profile, stop_processing=True)
        _rule(org_a, admin_profile, wait=None, position=1)
        _enters(_deal(org_a))
        assert AutomationWait.objects.count() == 1
        assert not AutomationRun.objects.exists()

    def test_a_rule_without_a_wait_acts_at_once(self, org_a, admin_profile):
        _rule(org_a, admin_profile, wait=None)
        _enters(_deal(org_a))
        assert Task.objects.count() == 1
        assert not AutomationWait.objects.exists()

    def test_one_wait_per_rule_and_record(self, org_a, admin_profile):
        rule, deal = _rule(org_a, admin_profile), _deal(org_a)
        _enters(deal)
        with pytest.raises(IntegrityError), transaction.atomic():
            AutomationWait.objects.create(
                org=org_a, rule=rule, record_id=deal.pk, due_at=timezone.now()
            )


@pytest.mark.django_db
class TestActing:
    def test_when_the_time_comes_it_acts_once(self, org_a, admin_profile):
        rule = _rule(org_a, admin_profile)
        _enters(_deal(org_a))
        _time_passes()
        assert run_due(org_a) == 1
        assert run_due(org_a) == 0
        assert Task.objects.get().title == "Follow up Acme"
        run = AutomationRun.objects.get()
        assert (run.rule_id, run.status) == (rule.pk, DONE)

    def test_not_when_the_field_has_moved_on(self, org_a, admin_profile):
        _rule(org_a, admin_profile)
        deal = _deal(org_a)
        _enters(deal)
        Opportunity.objects.filter(pk=deal.pk).update(lead_source="partner")
        _time_passes()
        assert run_due(org_a) == 0
        assert not Task.objects.exists() and not AutomationWait.objects.exists()

    def test_not_when_a_condition_no_longer_holds(self, org_a, admin_profile):
        condition = {"field": "name", "op": "eq", "value": "Acme"}
        _rule(org_a, admin_profile, conditions=[condition])
        deal = _deal(org_a)
        _enters(deal)
        Opportunity.objects.filter(pk=deal.pk).update(name="Renamed")
        _time_passes()
        assert run_due(org_a) == 0

    def test_an_old_value_condition_reads_the_value_it_had(self, org_a, admin_profile):
        conditions = [{"field": "amount", "op": "was", "value": 100}]
        trigger = {"event": "updated", "field": "amount", "to": None}
        _rule(org_a, admin_profile, trigger=trigger, conditions=conditions)
        deal = _deal(org_a, amount="250.00")
        _enters(deal, "amount", Decimal("100.00"), Decimal("250.00"))
        _time_passes()
        assert run_due(org_a) == 1

    def test_not_on_a_deleted_record(self, org_a, admin_profile):
        _rule(org_a, admin_profile)
        deal = _deal(org_a)
        _enters(deal)
        deal.delete()
        _time_passes()
        assert run_due(org_a) == 0

    @pytest.mark.parametrize(
        "change",
        [{"is_active": False}, {"paused_reason": "owner_left"}, {"owner": None}],
    )
    def test_not_when_the_rule_may_no_longer_run(self, org_a, admin_profile, change):
        rule = _rule(org_a, admin_profile)
        _enters(_deal(org_a))
        AutomationRule.objects.filter(pk=rule.pk).update(**change)
        _time_passes()
        assert run_due(org_a) == 0
        assert not Task.objects.exists()

    def test_a_step_that_fails_is_recorded(self, org_a, admin_profile, monkeypatch):
        _rule(org_a, admin_profile)
        _enters(_deal(org_a))
        _time_passes()
        monkeypatch.setattr(engine, "plan_action", lambda *a: 1 / 0)
        run_due(org_a)
        assert AutomationRun.objects.get().status == FAILED

    def test_past_the_hourly_limit_it_keeps_waiting(
        self, org_a, admin_profile, monkeypatch
    ):
        _rule(org_a, admin_profile)
        for name in ("One", "Two"):
            _enters(_deal(org_a, name))
        _time_passes()
        monkeypatch.setattr(engine, "RUNS_PER_HOUR", 1)
        assert run_due(org_a) == 1
        assert AutomationWait.objects.count() == 1

    def test_a_wait_restarted_meanwhile_is_not_claimed(
        self, org_a, admin_profile, monkeypatch
    ):
        _rule(org_a, admin_profile)
        deal = _deal(org_a)
        _enters(deal)
        _time_passes()
        real = engine._runs_since

        def restarted(org, window):
            _enters(deal)
            return real(org, window)

        monkeypatch.setattr(engine, "_runs_since", restarted)
        assert run_due(org_a) == 0
        assert AutomationWait.objects.get().due_at > timezone.now()

    def test_two_waiting_rules_cannot_set_each_other_off_forever(
        self, org_a, admin_profile
    ):
        def flips(to, back):
            action = {
                "type": "set_field",
                "target": "record",
                "field": "lead_source",
                "value": back,
            }
            _rule(
                org_a,
                admin_profile,
                wait=1,
                trigger={**TO_CALL, "to": to},
                actions=[action],
            )

        flips("call", "partner")
        flips("partner", "call")
        _enters(_deal(org_a))
        for _ in range(MAX_DEPTH + 3):
            _time_passes()
            run_due(org_a)
        assert AutomationRun.objects.count() == MAX_DEPTH
        assert not AutomationWait.objects.exists()

    def test_the_job_runs_every_org_and_only_its_own(self, org_a, org_b, admin_profile):
        _rule(org_a, admin_profile)
        _enters(_deal(org_a))
        _time_passes()
        with rls_org(org_b):
            assert run_due(org_b) == 0
        with rls_org(org_a):
            out = StringIO()
            call_command("run_waiting_rules", stdout=out)
        assert "1 rule(s) run" in out.getvalue()
        with rls_org(org_a):
            assert Task.objects.filter(org=org_a).count() == 1

    def test_one_orgs_failure_does_not_stop_the_rest(
        self, org_a, org_b, admin_profile, monkeypatch
    ):
        asked = []

        def broken(org):
            asked.append(org.pk)
            raise RuntimeError

        monkeypatch.setattr(engine, "run_due", broken)
        assert run_waiting_rules() == 0
        assert {org_a.pk, org_b.pk} <= set(asked)


@pytest.mark.django_db
class TestApi:
    def body(self, **fields):
        return {
            "name": "Chase",
            "object_key": "deal",
            "trigger": TO_CALL,
            "actions": [FOLLOW_UP],
            "wait_hours": 72,
            **fields,
        }

    def post(self, client, **fields):
        return client.post(RULES, self.body(**fields), format="json")

    def test_a_wait_is_saved_and_can_be_cleared(self, admin_client):
        made = self.post(admin_client)
        assert made.status_code == 201
        assert made.json()["wait_hours"] == 72
        url = f"{RULES}{made.json()['id']}/"
        cleared = admin_client.patch(url, {"wait_hours": None}, format="json")
        assert cleared.json()["wait_hours"] is None

    @pytest.mark.parametrize("hours", [0, -1, MAX_WAIT_HOURS + 1, "soon"])
    def test_a_wait_out_of_range_is_refused(self, admin_client, hours):
        refused = self.post(admin_client, wait_hours=hours)
        assert refused.status_code == 400
        assert "wait_hours" in refused.json()["errors"]

    def test_a_button_cannot_wait(self, admin_client):
        button = {"event": "button", "label": "Go", "who": "everyone"}
        refused = self.post(admin_client, trigger=button)
        assert refused.status_code == 400
        assert "wait_hours" in refused.json()["errors"]
        made = self.post(admin_client, trigger=button, wait_hours=None)
        assert made.status_code == 201
        url = f"{RULES}{made.json()['id']}/"
        refused = admin_client.patch(url, {"wait_hours": 1}, format="json")
        assert refused.status_code == 400

    def test_a_member_cannot_set_one(self, user_client):
        assert self.post(user_client).status_code == 403

    def test_the_list_counts_what_is_waiting(self, admin_client, org_a, admin_profile):
        _rule(org_a, admin_profile)
        _rule(org_a, admin_profile, name="Quiet", trigger=CREATED, position=1)
        _enters(_deal(org_a))
        rows = admin_client.get(RULES).json()["results"]
        assert {r["name"]: r["waiting"] for r in rows} == {"Chase": 1, "Quiet": 0}

    @pytest.mark.parametrize(
        ("change", "kept"),
        [
            ({"is_active": False}, 0),
            ({"wait_hours": 24}, 0),
            ({"trigger": {**TO_CALL, "to": "partner"}}, 0),
            ({"name": "Renamed"}, 1),
            ({"actions": [{**FOLLOW_UP, "title": "Call"}]}, 1),
        ],
    )
    def test_what_a_change_to_the_rule_forgets(
        self, admin_client, org_a, admin_profile, change, kept
    ):
        rule = _rule(org_a, admin_profile)
        _enters(_deal(org_a))
        answer = admin_client.patch(f"{RULES}{rule.pk}/", change, format="json")
        assert answer.status_code == 200
        assert AutomationWait.objects.count() == kept


@pytest.mark.django_db
@pytest.mark.postgres_only
def test_waits_are_isolated_by_row_level_security(org_a, org_b, admin_profile):
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL only")
    _rule(org_a, admin_profile)
    _enters(_deal(org_a))
    with rls_org(org_b):
        assert not AutomationWait.objects.exists()
    with rls_org(org_a):
        assert AutomationWait.objects.count() == 1

"""Rules on a schedule: every day or a day of the week, on each match once."""

from datetime import UTC, datetime, timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from automation import engine
from automation.engine import run_due
from automation.models import AutomationRule, AutomationRun
from automation.tasks import run_waiting_rules
from common.models import Org
from conftest import rls_org
from tasks.models import Task

RULES = "/api/automation/rules/"
# 2026-12-28 is a Monday.
MONDAYS = {"event": "schedule", "weekday": 0}
DAILY = {"event": "schedule", "weekday": None}
OPEN = {"field": "status", "op": "neq", "value": "Completed"}
RAISE = {
    "type": "set_field",
    "target": "record",
    "field": "priority",
    "value": "High",
}
# 04:30 in UTC is 10:00 in Kolkata.
MORNING = datetime(2026, 12, 28, 4, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def morning(monkeypatch, org_a):
    cache.clear()
    Org.objects.filter(pk=org_a.pk).update(timezone="Asia/Kolkata")
    org_a.refresh_from_db()
    clock = {"now": MORNING}
    monkeypatch.setattr(timezone, "now", lambda: clock["now"])
    return clock


def _rule(org, owner, *, trigger=MONDAYS, conditions=(OPEN,), **fields):
    values = {
        "name": "Weekly",
        "object_key": "task",
        "trigger": dict(trigger),
        "conditions": list(conditions),
        "actions": [dict(RAISE)],
        "owner": owner,
        "is_active": True,
        "switched_on_at": MORNING,
        **fields,
    }
    return AutomationRule.objects.create(org=org, **values)


def _tasks(org, count=1, status="New"):
    return [
        Task.objects.create(org=org, title=f"T{n}", priority="Low", status=status)
        for n in range(count)
    ]


@pytest.mark.django_db
class TestActing:
    def test_every_match_once_that_day(self, org_a, admin_profile):
        _rule(org_a, admin_profile)
        matching = _tasks(org_a, 3)
        _tasks(org_a, 2, status="Completed")
        assert run_due(org_a) == 3
        ran = set(AutomationRun.objects.values_list("record_id", flat=True))
        assert ran == {task.pk for task in matching}
        cache.clear()
        assert run_due(org_a) == 0

    def test_a_pass_that_died_does_not_act_twice(self, org_a, admin_profile):
        rule = _rule(org_a, admin_profile)
        _tasks(org_a, 2)
        assert run_due(org_a) == 2
        AutomationRun.objects.update(created_at=MORNING)
        # Its place was never stored.
        AutomationRule.objects.filter(pk=rule.pk).update(swept_on=None)
        cache.clear()
        assert run_due(org_a) == 0

    def test_only_on_its_weekday(self, org_a, admin_profile, morning):
        _rule(org_a, admin_profile)
        _tasks(org_a)
        morning["now"] = MORNING + timedelta(days=1)
        assert run_due(org_a) == 0
        morning["now"] = MORNING + timedelta(days=7)
        assert run_due(org_a) == 1
        morning["now"] = MORNING + timedelta(days=14)
        assert run_due(org_a) == 1

    def test_every_day(self, org_a, admin_profile, morning):
        _rule(org_a, admin_profile, trigger=DAILY)
        _tasks(org_a)
        assert run_due(org_a) == 1
        morning["now"] = MORNING + timedelta(days=1)
        assert run_due(org_a) == 1

    def test_the_weekday_and_hour_are_the_orgs_own(self, org_a, admin_profile, morning):
        Org.objects.filter(pk=org_a.pk).update(timezone="Pacific/Auckland")
        org_a.refresh_from_db()
        _rule(org_a, admin_profile)
        _tasks(org_a)
        # Sunday in UTC; 07:59, then 08:00, on Monday in Auckland.
        morning["now"] = datetime(2026, 12, 27, 18, 59, tzinfo=UTC)
        assert run_due(org_a) == 0
        morning["now"] = datetime(2026, 12, 27, 19, 0, tzinfo=UTC)
        assert run_due(org_a) == 1

    def test_a_long_list_is_done_over_several_passes(
        self, org_a, admin_profile, monkeypatch
    ):
        monkeypatch.setattr(engine, "LOOKS_PER_PASS", 2)
        _rule(org_a, admin_profile)
        _tasks(org_a, 5)
        assert [run_due(org_a) for _ in range(4)] == [2, 2, 1, 0]

    def test_rules_share_the_looks_of_a_pass(self, org_a, admin_profile, monkeypatch):
        monkeypatch.setattr(engine, "LOOKS_PER_PASS", 4)
        _rule(org_a, admin_profile)
        _rule(org_a, admin_profile, name="Second")
        _tasks(org_a, 3)
        assert [run_due(org_a) for _ in range(3)] == [4, 2, 0]

    def test_past_a_limit_the_rest_wait(self, org_a, admin_profile, monkeypatch):
        monkeypatch.setattr(engine, "WAITS_PER_PASS", 2)
        _rule(org_a, admin_profile)
        _tasks(org_a, 3)
        assert [run_due(org_a) for _ in range(3)] == [2, 1, 0]
        assert set(Task.objects.values_list("priority", flat=True)) == {"High"}

    def test_past_a_limit_before_any_record_it_starts_later(
        self, org_a, admin_profile, monkeypatch
    ):
        _rule(org_a, admin_profile)
        _tasks(org_a)
        monkeypatch.setattr(engine, "RUNS_PER_HOUR", 0)
        assert run_due(org_a) == 0
        monkeypatch.setattr(engine, "RUNS_PER_HOUR", 10)
        assert run_due(org_a) == 1

    def test_one_broken_record_does_not_stop_the_rest(
        self, org_a, admin_profile, monkeypatch
    ):
        _rule(org_a, admin_profile)
        _tasks(org_a, 3)
        real, calls = engine._values, []

        def values(*args):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError
            return real(*args)

        monkeypatch.setattr(engine, "_values", values)
        assert run_due(org_a) == 2

    @pytest.mark.parametrize(
        "change", [{"is_active": False}, {"paused_reason": "x"}, {"owner": None}]
    )
    def test_a_rule_that_may_not_act(self, org_a, admin_profile, change):
        rule = _rule(org_a, admin_profile)
        AutomationRule.objects.filter(pk=rule.pk).update(**change)
        _tasks(org_a)
        assert run_due(org_a) == 0

    def test_another_orgs_records_are_not_reached(self, org_a, org_b, admin_profile):
        _rule(org_a, admin_profile)
        with rls_org(org_b):
            _tasks(org_b)
        with rls_org(org_a):
            assert run_due(org_a) == 0


@pytest.mark.django_db
class TestVisits:
    """The job visits only the orgs with a rule that runs at a time."""

    def marked(self, org):
        return Org.objects.get(pk=org.pk).has_timed_rules

    def test_an_org_without_one_is_visited_once(self, org_a, monkeypatch):
        visited = []
        monkeypatch.setattr(engine, "run_due", lambda org: visited.append(org.pk) or 0)
        assert self.marked(org_a)
        run_waiting_rules()
        run_waiting_rules()
        assert visited.count(org_a.pk) == 1
        assert not self.marked(org_a)

    @pytest.mark.parametrize(
        "timed",
        [
            {"trigger": MONDAYS},
            {"trigger": {"event": "date", "field": "due_date", "days": 0}},
            {"trigger": {"event": "created"}, "wait_hours": 24},
        ],
    )
    def test_saving_one_brings_the_org_back(self, org_a, admin_profile, timed):
        run_waiting_rules()
        with rls_org(org_a):
            rule = _rule(org_a, admin_profile, trigger={"event": "created"})
            assert not self.marked(org_a)
            for name, value in timed.items():
                setattr(rule, name, value)
            rule.save()
        assert self.marked(org_a)
        run_waiting_rules()
        assert self.marked(org_a)
        with rls_org(org_a):
            rule.delete()
        run_waiting_rules()
        assert not self.marked(org_a)


@pytest.mark.django_db
class TestApi:
    def body(self, **fields):
        return {
            "name": "Weekly",
            "object_key": "task",
            "trigger": MONDAYS,
            "conditions": [OPEN],
            "actions": [RAISE],
            **fields,
        }

    @pytest.mark.parametrize("trigger", [MONDAYS, DAILY, {"event": "schedule"}])
    def test_saves(self, admin_client, trigger):
        body = self.body(trigger=trigger, is_active=True)
        response = admin_client.post(RULES, body, format="json")
        assert response.status_code == 201, response.json()
        assert response.json()["trigger"] == trigger

    @pytest.mark.parametrize("weekday", [7, -1, "0", True, 1.5])
    def test_the_weekday_must_be_one(self, admin_client, weekday):
        body = self.body(trigger={"event": "schedule", "weekday": weekday})
        response = admin_client.post(RULES, body, format="json")
        assert response.status_code == 400
        assert "trigger.weekday" in str(response.json())

    @pytest.mark.parametrize(
        ("fields", "error"),
        [
            ({"conditions": []}, "at least one condition"),
            ({"wait_hours": 24}, "Only a rule set off by a change can wait."),
            ({"trigger": {**MONDAYS, "field": "status"}}, "takes no field"),
            ({"trigger": {**MONDAYS, "days": 1}}, "days"),
            ({"trigger": {"event": "created", "weekday": 1}}, "weekday"),
        ],
    )
    def test_refused(self, admin_client, fields, error):
        response = admin_client.post(RULES, self.body(**fields), format="json")
        assert response.status_code == 400
        assert error in str(response.json())

    def test_the_catalogue_says_so(self, admin_client):
        objects = admin_client.get("/api/automation/catalogue/").json()["objects"]
        assert all(entry["repeats"] is True for entry in objects)

    def test_a_member_cannot(self, user_client):
        response = user_client.post(RULES, self.body(), format="json")
        assert response.status_code == 403

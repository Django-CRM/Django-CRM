"""Rules on a date: run from the org's morning, once a day per record."""

from datetime import UTC, date, datetime

import pytest
from django.core.cache import cache
from django.utils import timezone

from automation import engine
from automation.engine import run_due
from automation.limits import MAX_DATE_DAYS
from automation.models import DONE, FAILED, AutomationRule, AutomationRun
from common.models import CustomFieldDefinition, Org
from conftest import rls_org
from tasks.models import Task

RULES = "/api/automation/rules/"
DAY_BEFORE = {"event": "date", "field": "due_date", "days": -1}
RAISE = {
    "type": "set_field",
    "target": "record",
    "field": "priority",
    "value": "High",
}
# 04:30 in UTC is 10:00 in Kolkata.
MORNING = datetime(2026, 12, 28, 4, 30, tzinfo=UTC)
TOMORROW = date(2026, 12, 29)


@pytest.fixture(autouse=True)
def morning(monkeypatch, org_a):
    cache.clear()
    Org.objects.filter(pk=org_a.pk).update(timezone="Asia/Kolkata")
    org_a.refresh_from_db()
    clock = {"now": MORNING}
    monkeypatch.setattr(timezone, "now", lambda: clock["now"])
    return clock


def _rule(org, owner, *, trigger=DAY_BEFORE, conditions=(), **fields):
    values = {
        "name": "Due soon",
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


def _task(org, title="Call", due=TOMORROW, **values):
    values = {"priority": "Low", "status": "New", **values}
    return Task.objects.create(org=org, title=title, due_date=due, **values)


@pytest.mark.django_db
class TestActing:
    def test_only_the_records_whose_day_has_come(self, org_a, admin_profile):
        rule = _rule(org_a, admin_profile)
        due = _task(org_a)
        for other in (date(2026, 12, 28), date(2026, 12, 30), None):
            _task(org_a, "Other", other)
        assert run_due(org_a) == 1
        run = AutomationRun.objects.get()
        assert (run.rule_id, run.record_id, run.status) == (rule.pk, due.pk, DONE)
        due.refresh_from_db()
        assert due.priority == "High"

    @pytest.mark.parametrize(
        ("days", "due"),
        [(0, date(2026, 12, 28)), (3, date(2026, 12, 25)), (-7, date(2027, 1, 4))],
    )
    def test_before_on_and_after(self, org_a, admin_profile, days, due):
        _rule(org_a, admin_profile, trigger={**DAY_BEFORE, "days": days})
        _task(org_a, due=due)
        assert run_due(org_a) == 1

    def test_once_a_day(self, org_a, admin_profile):
        _rule(org_a, admin_profile)
        _task(org_a)
        assert run_due(org_a) == 1
        assert run_due(org_a) == 0
        # The run is remembered without the cache.
        cache.clear()
        assert run_due(org_a) == 0

    def test_a_failed_run_is_not_tried_again_that_day(
        self, org_a, admin_profile, monkeypatch
    ):
        _rule(org_a, admin_profile)
        _task(org_a)
        monkeypatch.setattr(engine, "plan_action", lambda *a: 1 / 0)
        run_due(org_a)
        cache.clear()
        run_due(org_a)
        assert AutomationRun.objects.get().status == FAILED

    def test_a_record_added_later_that_day_still_counts(self, org_a, admin_profile):
        _rule(org_a, admin_profile)
        assert run_due(org_a) == 0
        _task(org_a)
        assert run_due(org_a) == 1

    def test_not_before_the_orgs_morning(self, org_a, admin_profile, morning):
        _rule(org_a, admin_profile)
        _task(org_a)
        # 07:59, then 08:00, in Kolkata.
        morning["now"] = datetime(2026, 12, 28, 2, 29, tzinfo=UTC)
        assert run_due(org_a) == 0
        morning["now"] = datetime(2026, 12, 28, 2, 30, tzinfo=UTC)
        assert run_due(org_a) == 1

    def test_the_day_is_the_orgs_own(self, org_a, admin_profile, morning):
        Org.objects.filter(pk=org_a.pk).update(timezone="Pacific/Auckland")
        org_a.refresh_from_db()
        _rule(org_a, admin_profile)
        _task(org_a, due=date(2026, 12, 30))
        # Still the 28th in UTC, already the morning of the 29th in Auckland.
        morning["now"] = datetime(2026, 12, 28, 20, 0, tzinfo=UTC)
        assert run_due(org_a) == 1

    def test_conditions_are_checked(self, org_a, admin_profile):
        condition = {"field": "status", "op": "neq", "value": "Completed"}
        _rule(org_a, admin_profile, conditions=[condition])
        _task(org_a, status="Completed")
        assert run_due(org_a) == 0
        _task(org_a, "Open")
        assert run_due(org_a) == 1

    @pytest.mark.parametrize(
        "change", [{"is_active": False}, {"paused_reason": "x"}, {"owner": None}]
    )
    def test_not_when_the_rule_may_not_run(self, org_a, admin_profile, change):
        rule = _rule(org_a, admin_profile)
        AutomationRule.objects.filter(pk=rule.pk).update(**change)
        _task(org_a)
        assert run_due(org_a) == 0

    def test_past_the_hourly_limit_the_rest_run_later(
        self, org_a, admin_profile, morning, monkeypatch
    ):
        monkeypatch.setattr(engine, "RUNS_PER_HOUR", 1)
        _rule(org_a, admin_profile)
        _task(org_a, "One")
        _task(org_a, "Two")
        assert run_due(org_a) == 1
        assert run_due(org_a) == 0
        AutomationRun.objects.update(created_at=MORNING)
        morning["now"] = datetime(2026, 12, 28, 5, 30, tzinfo=UTC)
        assert run_due(org_a) == 1

    def test_a_custom_date_field(self, org_a, admin_profile):
        definition = CustomFieldDefinition.objects.create(
            org=org_a,
            target_model="Task",
            key="renews",
            label="Renews",
            field_type="date",
        )
        trigger = {**DAY_BEFORE, "field": "custom_fields.renews"}
        _rule(org_a, admin_profile, trigger=trigger)
        _task(org_a, due=None, custom_fields={"renews": "2026-12-29"})
        _task(org_a, due=None, custom_fields={"renews": "2026-12-30"})
        definition.is_active = False
        definition.save()
        assert run_due(org_a) == 0
        definition.is_active = True
        definition.save()
        assert run_due(org_a) == 1

    def test_another_orgs_records_are_not_reached(self, org_a, org_b, admin_profile):
        _rule(org_a, admin_profile)
        with rls_org(org_b):
            _task(org_b)
        with rls_org(org_a):
            assert run_due(org_a) == 0

    def test_a_save_does_not_set_it_off(self, org_a, admin_profile):
        _rule(org_a, admin_profile)
        task = _task(org_a)
        change = engine_change(task)
        engine.process([change])
        assert not AutomationRun.objects.exists()


def engine_change(task):
    from automation.capture import Change

    moved = {"due_date": (None, "2026-12-29")}
    return Change(task.org_id, "task", task.pk, "updated", moved)


@pytest.mark.django_db
class TestApi:
    def post(self, client, trigger, **fields):
        body = {
            "name": "Due soon",
            "object_key": "task",
            "trigger": trigger,
            "actions": [RAISE],
            **fields,
        }
        return client.post(RULES, body, format="json")

    def test_a_date_rule_is_saved(self, admin_client):
        made = self.post(admin_client, DAY_BEFORE)
        assert made.status_code == 201, made.content
        assert made.json()["trigger"] == DAY_BEFORE

    @pytest.mark.parametrize(
        ("change", "path"),
        [
            ({"field": None}, "trigger.field"),
            ({"field": "priority"}, "trigger.field"),
            ({"field": ["due_date"]}, "trigger.field"),
            ({"days": None}, "trigger.days"),
            ({"days": True}, "trigger.days"),
            ({"days": 1.5}, "trigger.days"),
            ({"days": MAX_DATE_DAYS + 1}, "trigger.days"),
            ({"days": -MAX_DATE_DAYS - 1}, "trigger.days"),
            ({"to": "2026-12-29"}, "trigger.to"),
        ],
    )
    def test_a_bad_date_trigger_is_refused(self, admin_client, change, path):
        refused = self.post(admin_client, {**DAY_BEFORE, **change})
        assert refused.status_code == 400
        assert path in refused.json()["errors"]

    def test_days_belong_to_a_date_trigger_only(self, admin_client):
        refused = self.post(admin_client, {"event": "created", "days": 1})
        assert "trigger" in refused.json()["errors"]

    def test_an_event_that_is_not_text_is_refused(self, admin_client):
        refused = self.post(admin_client, {"event": ["date"]})
        assert refused.status_code == 400

    def test_it_cannot_also_wait(self, admin_client):
        refused = self.post(admin_client, DAY_BEFORE, wait_hours=24)
        assert "wait_hours" in refused.json()["errors"]

    def test_an_old_value_condition_is_refused(self, admin_client):
        was = {"field": "status", "op": "was", "value": "New"}
        refused = self.post(admin_client, DAY_BEFORE, conditions=[was])
        assert "conditions[0].op" in refused.json()["errors"]

    def test_a_member_cannot_make_one(self, user_client):
        assert self.post(user_client, DAY_BEFORE).status_code == 403

    def test_the_catalogue_names_the_date_fields(self, admin_client):
        objects = admin_client.get("/api/automation/catalogue/").json()["objects"]
        dates = {o["key"]: o["date_fields"] for o in objects}
        assert dates["task"] == ["due_date"]
        assert dates["lead"] == ["close_date", "next_follow_up"]
        assert dates["contact"] == []

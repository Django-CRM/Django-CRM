"""Buttons on a record: who sees one, who may click it, as whom it acts."""

import uuid
from unittest.mock import patch

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from automation import plan
from automation.actions import render
from automation.limits import RUNS_PER_HOUR
from automation.models import DONE, FAILED, SKIPPED, AutomationRule, AutomationRun
from automation.plan import Runnable, register_plan_hook
from automation.validation import validate_rule
from common.models import Activity, Notification, PersonalAccessToken, Profile, User
from common.testing import _make_authenticated_client
from leads.models import Lead
from tasks.models import Task
from webhooks.models import WebhookDelivery, WebhookEndpoint

BUTTONS = "/api/automation/buttons/"
RULES = "/api/automation/rules/"
BUTTON = {"event": "button", "label": "Qualify", "who": "everyone"}
DELIVER = "webhooks.emit.deliver_webhook.delay"
EMAIL = "automation.actions.send_member_email.delay"


@pytest.fixture(autouse=True)
def fresh_state():
    saved = list(plan._HOOKS)
    cache.clear()
    yield
    plan._HOOKS[:] = saved


def _member(org, name, *, role="USER"):
    user = User.objects.create_user(
        email=f"{name.lower()}@example.com", password="testpass123", name=name
    )
    return Profile.objects.create(user=user, org=org, role=role, is_active=True)


@pytest.fixture
def meera(org_a):
    return _member(org_a, "Meera")


@pytest.fixture
def lead(org_a, meera):
    lead = Lead.objects.create(
        org=org_a,
        first_name="Asha",
        last_name="Rao",
        title="Asha Rao",
        status="assigned",
    )
    lead.assigned_to.add(meera)
    return lead


def _client(profile):
    return _make_authenticated_client(profile.user, profile.org, profile)


def _set(field, value, target="record"):
    return {"type": "set_field", "target": target, "field": field, "value": value}


def _notify(person, message):
    return {"type": "notify", "to": [], "people": [str(person.pk)], "message": message}


def _task(assign_to, title="Call {name}"):
    return {
        "type": "create_task",
        "title": title,
        "due_in_days": None,
        "priority": "High",
        "assign_to": assign_to,
        "person": None,
    }


def _button(org, owner, actions=None, *, object_key="lead", conditions=(), **trigger):
    return AutomationRule.objects.create(
        org=org,
        name="Qualify rule",
        object_key=object_key,
        trigger={**BUTTON, **trigger},
        conditions=list(conditions),
        actions=actions or [_set("status", "in process")],
        owner=owner,
        is_active=True,
    )


def _list(client, record, key="lead"):
    return client.get(BUTTONS, {"object": key, "record": str(record.pk)})


def _labels(client, record):
    response = _list(client, record)
    assert response.status_code == 200, response.data
    return [row["label"] for row in response.data["results"]]


def _click(client, rule, record, **body):
    return client.post(
        f"{BUTTONS}{rule.pk}/click/", {"record_id": str(record.pk), **body}, "json"
    )


@pytest.mark.django_db
class TestSavingAButton:
    def _errors(self, org, trigger):
        return validate_rule(
            org,
            {
                "object_key": "lead",
                "trigger": trigger,
                "match": "all",
                "conditions": [],
                "actions": [_set("status", "in process")],
            },
        )

    def test_a_full_button_is_valid(self, org_a):
        full = {**BUTTON, "who": "admins", "confirm": True, "ask": "Reason"}
        assert self._errors(org_a, full) == {}

    def test_an_admin_saves_one_through_the_api(self, admin_client):
        body = {
            "name": "Qualify",
            "object_key": "lead",
            "trigger": {**BUTTON, "confirm": False, "ask": None},
            "actions": [_set("status", "in process")],
        }
        response = admin_client.post(RULES, body, "json")
        assert response.status_code == 201, response.data
        assert response.data["trigger"] == body["trigger"]

    @pytest.mark.parametrize(
        ("change", "path"),
        [
            ({"label": ""}, "trigger.label"),
            ({"label": None}, "trigger.label"),
            ({"label": ["x"]}, "trigger.label"),
            ({"label": "x" * 41}, "trigger.label"),
            ({"who": "root"}, "trigger.who"),
            ({"who": ["admins"]}, "trigger.who"),
            ({"confirm": "yes"}, "trigger.confirm"),
            ({"ask": ""}, "trigger.ask"),
            ({"ask": 3}, "trigger.ask"),
            ({"ask": "x" * 121}, "trigger.ask"),
            ({"field": "status"}, "trigger.field"),
            ({"to": "x"}, "trigger.to"),
            ({"org": "x"}, "trigger"),
        ],
    )
    def test_a_malformed_button_is_refused(self, org_a, change, path):
        assert list(self._errors(org_a, {**BUTTON, **change})) == [path]

    def test_other_triggers_take_no_button_settings(self, org_a):
        errors = self._errors(org_a, {"event": "created", "label": "Qualify"})
        assert list(errors) == ["trigger"]

    def test_a_save_never_sets_a_button_off(
        self, org_a, admin_profile, admin_client, lead
    ):
        _button(org_a, admin_profile)
        admin_client.patch(f"/api/leads/{lead.pk}/", {"title": "New"}, "json")
        assert not AutomationRun.objects.exists()


@pytest.mark.django_db
class TestSeeingButtons:
    def test_what_a_member_who_can_edit_the_record_gets(
        self, org_a, admin_profile, meera, lead
    ):
        rule = _button(org_a, admin_profile, confirm=True, ask="Reason")
        assert _list(_client(meera), lead).data == {
            "results": [
                {
                    "id": str(rule.pk),
                    "label": "Qualify",
                    "confirm": True,
                    "ask": "Reason",
                }
            ]
        }

    def test_an_admins_button_is_only_shown_to_admins(
        self, org_a, admin_profile, meera, lead
    ):
        _button(org_a, admin_profile, who="admins")
        assert _labels(_client(admin_profile), lead) == ["Qualify"]
        assert _labels(_client(meera), lead) == []

    def test_only_active_buttons_of_this_object_whose_conditions_hold(
        self, org_a, admin_profile, lead
    ):
        def holds(value):
            return [{"field": "status", "op": "eq", "value": value}]

        _button(org_a, admin_profile, label="Yes", conditions=holds("assigned"))
        _button(org_a, admin_profile, label="Other status", conditions=holds("closed"))
        _button(org_a, admin_profile, label="Contact", object_key="contact")
        off = _button(org_a, admin_profile, label="Off")
        AutomationRule.objects.filter(pk=off.pk).update(is_active=False)
        _button(org_a, None, label="Nobody's")
        created = _button(org_a, admin_profile)
        AutomationRule.objects.filter(pk=created.pk).update(
            trigger={"event": "created", "field": None, "to": None}
        )
        assert _labels(_client(admin_profile), lead) == ["Yes"]

    def test_a_button_over_the_plan_is_not_shown(self, org_a, admin_profile, lead):
        rule = _button(org_a, admin_profile)

        class Hook:
            def may_switch_on(self, org, rule):
                return None

            def runnable(self, org, rules):
                return Runnable(frozenset(), {}, None)

        register_plan_hook(Hook())
        assert _labels(_client(admin_profile), lead) == []
        assert _click(_client(admin_profile), rule, lead).status_code == 404

    def test_another_orgs_button_is_never_shown(
        self, org_a, org_b, admin_profile, lead
    ):
        _button(org_b, _member(org_b, "Zed", role="ADMIN"))
        assert _labels(_client(admin_profile), lead) == []

    def test_a_record_the_caller_cannot_read_is_404(
        self, org_a, org_b, admin_profile, lead
    ):
        _button(org_a, admin_profile)
        assert _list(_client(_member(org_a, "Ravi")), lead).status_code == 404
        outsider = _client(_member(org_b, "Zed", role="ADMIN"))
        assert _list(outsider, lead).status_code == 404

    @pytest.mark.parametrize(
        "params",
        [
            {},
            {"object": "lead"},
            {"object": "lead", "record": "nope"},
            {"record": str(uuid.uuid4())},
        ],
    )
    def test_malformed_input_is_400(self, admin_client, params):
        assert admin_client.get(BUTTONS, params).status_code == 400

    def test_an_unknown_object_is_404(self, admin_client, lead):
        assert _list(admin_client, lead, "nothing").status_code == 404

    def test_a_signed_out_caller_and_a_token_are_refused(self, meera, lead):
        assert _list(APIClient(), lead).status_code in (401, 403)
        raw, _ = PersonalAccessToken.generate(profile=meera, name="ci")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
        assert _list(client, lead).status_code in (401, 403)


@pytest.mark.django_db
class TestClicking:
    def test_it_runs_the_actions_as_the_person_who_clicked(
        self, org_a, admin_profile, meera, lead
    ):
        rule = _button(org_a, admin_profile)
        response = _click(_client(meera), rule, lead)
        assert (response.status_code, response.data) == (200, {"status": DONE})
        lead.refresh_from_db()
        assert lead.status == "in process"
        run = AutomationRun.objects.get()
        assert (run.rule, run.record_id, run.status) == (rule, lead.pk, DONE)
        assert (run.clicked_by, run.answer) == (meera, "")
        feed = Activity.objects.filter(entity_id=lead.pk).order_by("created_at").last()
        assert feed.user == meera

    def test_the_history_says_who_clicked_and_what_they_wrote(
        self, org_a, admin_profile, meera, lead
    ):
        rule = _button(org_a, admin_profile, ask="Reason")
        _click(_client(meera), rule, lead, answer=" Big budget ")
        response = _client(admin_profile).get(f"{RULES}{rule.pk}/runs/")
        row = response.data["results"][0]
        assert row["clicked_by"] == {"id": str(meera.pk), "name": "Meera"}
        assert row["answer"] == "Big budget"

    def test_a_member_cannot_reach_through_it_what_they_cannot_edit(
        self, org_a, admin_profile, meera
    ):
        """The rule's owner may edit the account; the person clicking may not."""
        from accounts.models import Account
        from opportunity.models import DealPipeline, Opportunity

        account = Account.objects.create(org=org_a, name="Secret Holdings")
        deal = Opportunity.objects.create(
            org=org_a,
            name="Renewal",
            account=account,
            pipeline=DealPipeline.default_for(org_a),
            stage="QUALIFICATION",
        )
        deal.assigned_to.add(meera)
        actions = [_set("name", "Renamed"), _set("city", "Pune", target="parent")]
        rule = _button(org_a, admin_profile, actions, object_key="deal")
        response = _click(_client(meera), rule, deal)
        assert response.status_code == 409
        assert "Secret" not in str(response.data)
        account.refresh_from_db()
        deal.refresh_from_db()
        assert (account.city or "", deal.name) == ("", "Renewal")
        assert AutomationRun.objects.get().status == FAILED

    def test_a_refusal_about_this_record_is_told_to_the_person(
        self, org_a, admin_profile, lead
    ):
        rule = _button(org_a, admin_profile, [_set("email", "not an email")])
        response = _click(_client(admin_profile), rule, lead)
        assert response.status_code == 409
        run = AutomationRun.objects.get()
        assert run.reason and run.reason in response.data["detail"]
        # Nothing ran, so the next click need not wait.
        assert _click(_client(admin_profile), rule, lead).status_code == 409

    def test_the_answer_reaches_messages_tasks_and_text_fields(
        self, org_a, admin_profile, meera, lead
    ):
        actions = [
            _notify(admin_profile, "{name}: {answer}"),
            _task("owner", "Why: {answer}"),
            _set("job_title", "{answer}"),
        ]
        rule = _button(org_a, admin_profile, actions, ask="Reason")
        with patch(EMAIL):
            assert (
                _click(
                    _client(meera), rule, lead, answer="Has {name} budget"
                ).status_code
                == 200
            )
        lead.refresh_from_db()
        assert lead.job_title == "Has {name} budget"
        note = Notification.objects.get(verb="automation.message")
        assert note.data["message"].endswith(": Has {name} budget")
        task = Task.objects.get()
        assert task.title == "Why: Has {name} budget"
        assert task.created_by == meera.user
        # "The rule's owner" stays the admin, not whoever clicked.
        assert list(task.assigned_to.all()) == [admin_profile]

    def test_a_webhook_says_who_clicked_and_what_they_wrote(
        self, org_a, admin_profile, meera, lead
    ):
        endpoint = WebhookEndpoint.objects.create(
            org=org_a,
            url="https://example.com/hook",
            events=[],
            created_by=admin_profile.user,
        )
        rule = _button(
            org_a,
            admin_profile,
            [{"type": "webhook", "endpoint": str(endpoint.pk)}],
            ask="Reason",
        )
        with patch(DELIVER):
            _click(_client(meera), rule, lead, answer="Budget")
        data = WebhookDelivery.objects.get().payload["data"]
        assert data["answer"] == "Budget"
        assert data["clicked_by"] == {"id": str(meera.pk), "name": "Meera"}

    @pytest.mark.parametrize("answer", [None, "", "   ", "x" * 501, ["a"]])
    def test_a_missing_or_malformed_answer_is_refused(
        self, org_a, admin_profile, lead, answer
    ):
        rule = _button(org_a, admin_profile, ask="Reason")
        body = {} if answer is None else {"answer": answer}
        response = _click(_client(admin_profile), rule, lead, **body)
        assert response.status_code == 400
        assert "answer" in response.data["errors"]
        assert not AutomationRun.objects.exists()

    def test_a_readable_record_the_person_cannot_edit_is_403(
        self, org_a, admin_profile, meera, lead
    ):
        rule = _button(org_a, admin_profile)
        nothing = patch(
            "common.object_registry.ObjectEntry.editable",
            lambda self, profile: self.model.objects.none(),
        )
        with nothing:
            assert _labels(_client(meera), lead) == []
            assert _click(_client(meera), rule, lead).status_code == 403
        assert not AutomationRun.objects.exists()

    def test_a_member_cannot_click_an_admins_button(
        self, org_a, admin_profile, meera, lead
    ):
        rule = _button(org_a, admin_profile, who="admins")
        assert _click(_client(meera), rule, lead).status_code == 404
        assert _click(_client(admin_profile), rule, lead).status_code == 200

    def test_an_unreadable_record_another_org_and_a_non_button_are_404(
        self, org_a, org_b, admin_profile, lead
    ):
        rule = _button(org_a, admin_profile)
        assert _click(_client(_member(org_a, "Ravi")), rule, lead).status_code == 404
        zed = _member(org_b, "Zed", role="ADMIN")
        assert _click(_client(zed), rule, lead).status_code == 404
        theirs = _button(org_b, zed)
        assert _click(_client(admin_profile), theirs, lead).status_code == 404
        AutomationRule.objects.filter(pk=rule.pk).update(
            trigger={"event": "created", "field": None, "to": None}
        )
        assert _click(_client(admin_profile), rule, lead).status_code == 404
        assert not AutomationRun.objects.exists()

    def test_a_button_whose_conditions_stopped_holding_is_404(
        self, org_a, admin_profile, lead
    ):
        holds = [{"field": "status", "op": "eq", "value": "closed"}]
        rule = _button(org_a, admin_profile, conditions=holds)
        assert _click(_client(admin_profile), rule, lead).status_code == 404

    @pytest.mark.parametrize("record_id", [None, "nope", ["x"]])
    def test_a_malformed_record_is_400(self, org_a, admin_profile, record_id):
        rule = _button(org_a, admin_profile)
        response = _client(admin_profile).post(
            f"{BUTTONS}{rule.pk}/click/", {"record_id": record_id}, "json"
        )
        assert response.status_code == 400

    def test_its_changes_set_off_other_rules(self, org_a, admin_profile, meera, lead):
        rule = _button(org_a, admin_profile)
        follow = _button(org_a, admin_profile, [_set("city", "Pune")])
        AutomationRule.objects.filter(pk=follow.pk).update(
            trigger={"event": "updated", "field": "status", "to": "in process"}
        )
        _click(_client(meera), rule, lead)
        lead.refresh_from_db()
        assert lead.city == "Pune"
        later = AutomationRun.objects.get(rule=follow)
        assert later.triggered_by.rule == rule
        assert later.clicked_by is None


@pytest.mark.django_db
class TestRepeatedClicks:
    def test_a_double_click_runs_once(self, org_a, admin_profile, meera, lead):
        rule = _button(org_a, admin_profile)
        assert _click(_client(meera), rule, lead).status_code == 200
        assert _click(_client(meera), rule, lead).status_code == 429
        assert AutomationRun.objects.count() == 1

    def test_a_person_may_only_click_so_often(self, org_a, admin_profile, lead):
        rule = _button(org_a, admin_profile)
        client = _client(admin_profile)
        with patch.dict(
            SimpleRateThrottle.THROTTLE_RATES, {"automation_button": "1/hour"}
        ):
            assert _click(client, rule, lead).status_code == 200
            cache.delete(f"automation-button:{rule.pk}:{lead.pk}")
            assert _click(client, rule, lead).status_code == 429

    def test_the_orgs_hourly_limit_holds(self, org_a, admin_profile, lead):
        rule = _button(org_a, admin_profile)
        with patch("automation.engine._runs_since", return_value=RUNS_PER_HOUR):
            assert _click(_client(admin_profile), rule, lead).status_code == 429
        assert AutomationRun.objects.get().status == SKIPPED
        lead.refresh_from_db()
        assert lead.status == "assigned"


def test_a_placeholder_inside_a_name_or_an_answer_stays_text():
    assert render("{name} {answer}", "{answer}", "{name}") == "{answer} {name}"
    assert render("{name} {answer}", "Acme") == "Acme {answer}"

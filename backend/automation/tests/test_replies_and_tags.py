"""Rules set off by a ticket reply, and the action that adds and removes tags."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from automation import plan
from automation.actions import RunContext, StepSkipped, plan_action
from automation.capture import AGENT_REPLIED, CUSTOMER_REPLIED, suppress_rules
from automation.engine import try_rule
from automation.models import DONE, FAILED, AutomationRule, AutomationRun
from automation.objects import adapter_for
from automation.validation import validate_rule
from cases.inbound.parser import parse_raw_email
from cases.inbound.pipeline import ingest
from cases.models import Case, EmailMessage, InboundMailbox
from common.models import Comment, Tags
from common.portal_auth import mint_portal_token
from common.tests.object_records import make_record
from conftest import rls_org
from contacts.models import Contact

BASE = "/api/automation/"
RULES = f"{BASE}rules/"
OBJECTS = ("lead", "contact", "account", "deal", "ticket", "task")


@pytest.fixture(autouse=True)
def fresh_state():
    saved = list(plan._HOOKS)
    cache.clear()
    with patch("cases.tasks.notify_portal_contacts.delay"):
        yield
    plan._HOOKS[:] = saved


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def ticket(org_a):
    return Case.objects.create(
        org=org_a, name="Login broken", status="New", priority="Low"
    )


@pytest.fixture
def pat(org_a, ticket):
    contact = Contact.objects.create(
        org=org_a, first_name="Pat", last_name="Smith", email="pat@example.com"
    )
    ticket.contacts.add(contact)
    return contact


def _tag(org, name, **values):
    return Tags.objects.create(org=org, name=name, **values)


def _tags(add=(), remove=()):
    return {
        "type": "change_tags",
        "add": [str(tag.pk) for tag in add],
        "remove": [str(tag.pk) for tag in remove],
    }


def _on(event):
    return {"event": event, "field": None, "to": None}


URGENT = {
    "type": "set_field",
    "target": "record",
    "field": "priority",
    "value": "Urgent",
}


def _rule(org, owner, event=CUSTOMER_REPLIED, actions=(URGENT,), **values):
    fields = {
        "name": "On reply",
        "object_key": "ticket",
        "conditions": [],
        "is_active": True,
        **values,
    }
    return AutomationRule.objects.create(
        org=org, owner=owner, trigger=_on(event), actions=list(actions), **fields
    )


def _runs(org):
    return list(AutomationRun.objects.filter(org=org).order_by("created_at"))


def _comment(ticket, **values):
    return Comment.objects.create(
        org=ticket.org,
        content_type=ContentType.objects.get_for_model(Case),
        object_id=ticket.pk,
        comment="Any news?",
        **values,
    )


def _names(record):
    return sorted(record.tags.values_list("name", flat=True))


# Replies


def test_a_portal_reply_sets_off_the_customer_rule_only(
    org_a, admin_profile, ticket, pat, commit
):
    rule = _rule(org_a, admin_profile)
    _rule(org_a, admin_profile, AGENT_REPLIED, name="On ours")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {mint_portal_token(pat)}")

    with commit():
        response = client.post(
            f"/api/portal/cases/{ticket.pk}/comment/",
            {"comment": "Any news?"},
            format="json",
        )

    assert response.status_code == 201, response.content
    ticket.refresh_from_db()
    assert ticket.priority == "Urgent"
    assert [(run.rule, run.status) for run in _runs(org_a)] == [(rule, DONE)]


@pytest.mark.parametrize(("internal", "ran"), [(False, True), (True, False)])
def test_an_agents_reply_counts_and_their_note_does_not(
    admin_client, org_a, admin_profile, ticket, commit, internal, ran
):
    rule = _rule(org_a, admin_profile, AGENT_REPLIED)
    _rule(org_a, admin_profile, CUSTOMER_REPLIED, name="On theirs")

    with commit():
        response = admin_client.post(
            f"/api/cases/{ticket.pk}/",
            {"comment": "Fixed.", "is_internal": internal},
            format="json",
        )

    assert response.status_code == 200, response.content
    assert [run.rule for run in _runs(org_a)] == ([rule] if ran else [])


def test_a_note_made_public_later_is_not_a_reply(org_a, admin_profile, ticket, commit):
    _rule(org_a, admin_profile, AGENT_REPLIED)
    note = _comment(ticket, commented_by=admin_profile, is_internal=True)

    with commit():
        note.is_internal = False
        note.save()

    assert _runs(org_a) == []


def test_a_comment_on_another_kind_of_record_is_not_a_reply(
    org_a, admin_profile, commit
):
    _rule(org_a, admin_profile, AGENT_REPLIED)
    lead = make_record("lead", org_a)

    with commit():
        Comment.objects.create(
            org=org_a,
            content_type=ContentType.objects.get_for_model(type(lead)),
            object_id=lead.pk,
            comment="Called them",
            commented_by=admin_profile,
        )

    assert _runs(org_a) == []


def _email(message_id, *, in_reply_to="", sender="pat@example.com"):
    headers = [
        f"From: Pat <{sender}>",
        "To: support@acme.com",
        "Subject: Login broken",
        "Date: Sat, 9 May 2026 12:00:00 +0000",
        f"Message-ID: <{message_id}>",
    ]
    if in_reply_to:
        headers.append(f"In-Reply-To: <{in_reply_to}>")
    return parse_raw_email("\r\n".join(headers) + "\r\n\r\nStill broken.")


@pytest.fixture
def mailbox(org_a):
    return InboundMailbox.objects.create(
        org=org_a,
        address="support@acme.com",
        provider="ses",
        webhook_secret="s",
        default_priority="Low",
        is_active=True,
    )


def test_an_emailed_reply_sets_off_the_rule_once(org_a, admin_profile, mailbox, commit):
    rule = _rule(org_a, admin_profile)

    with commit():
        opened = ingest(_email("m1@example.com"), mailbox)
    # The email that opens a ticket is a new ticket, not a reply to one.
    assert opened.created_case and _runs(org_a) == []

    reply = _email("m2@example.com", in_reply_to="m1@example.com")
    with commit():
        ingest(reply, mailbox)
    with commit():
        ingest(reply, mailbox)

    opened.case.refresh_from_db()
    assert opened.case.priority == "Urgent"
    assert [run.rule for run in _runs(org_a)] == [rule]


def test_a_reply_that_reopens_the_ticket_is_seen_reopened(
    org_a, admin_profile, ticket, commit
):
    Case.objects.filter(pk=ticket.pk).update(
        status="Closed", closed_on=timezone.localdate() - timedelta(days=1)
    )
    still_open = [{"field": "status", "op": "neq", "value": "Closed"}]
    rule = _rule(org_a, admin_profile, conditions=still_open)

    with commit():
        _comment(ticket)

    assert [run.rule for run in _runs(org_a)] == [rule]


def test_a_reply_rolled_back_sets_nothing_off(org_a, admin_profile, ticket, commit):
    _rule(org_a, admin_profile)

    with commit():
        with pytest.raises(RuntimeError), transaction.atomic():
            _comment(ticket)
            raise RuntimeError

    assert _runs(org_a) == []


def test_a_reply_inside_suppressed_work_sets_nothing_off(
    org_a, admin_profile, ticket, commit
):
    _rule(org_a, admin_profile)

    with commit(), suppress_rules():
        _comment(ticket)

    assert _runs(org_a) == []


def test_a_reply_is_not_an_update_or_a_create(org_a, admin_profile, ticket, commit):
    _rule(org_a, admin_profile, "updated")
    _rule(org_a, admin_profile, "created")

    with commit():
        _comment(ticket)

    assert _runs(org_a) == []


def test_another_orgs_rules_ignore_the_reply(
    org_a, org_b, admin_profile, profile_b, ticket, commit
):
    with rls_org(org_b):
        _rule(org_b, profile_b)

    with commit():
        _comment(ticket)

    with rls_org(org_b):
        assert _runs(org_b) == []


def test_only_tickets_offer_the_reply_triggers(org_a):
    def errors(key, trigger):
        rule = {"object_key": key, "trigger": trigger, "actions": [_note()]}
        return validate_rule(org_a, rule)

    def _note():
        return {
            "type": "notify",
            "to": ["admins"],
            "people": [],
            "message": "{name}",
        }

    for event in (CUSTOMER_REPLIED, AGENT_REPLIED):
        assert errors("ticket", _on(event)) == {}
        for key in set(OBJECTS) - {"ticket"}:
            assert list(errors(key, _on(event))) == ["trigger.event"]
        assert list(errors("ticket", {**_on(event), "field": "status"})) == [
            "trigger.field"
        ]
        assert list(errors("ticket", {**_on(event), "to": "New"})) == ["trigger.to"]


def test_a_reply_trigger_has_no_old_value_to_compare(org_a):
    rule = {
        "object_key": "ticket",
        "trigger": _on(CUSTOMER_REPLIED),
        "conditions": [{"field": "status", "op": "was", "value": "Closed"}],
        "actions": [URGENT],
    }

    assert list(validate_rule(org_a, rule)) == ["conditions[0].op"]


# Tags


@pytest.mark.parametrize("key", OBJECTS)
def test_tags_are_added_and_removed_and_the_rest_stay(org_a, admin_profile, key):
    vip, old, kept = (_tag(org_a, name) for name in ("VIP", "Old", "Kept"))
    record = make_record(key, org_a)
    record.tags.add(old, kept)
    action = _tags(add=[vip], remove=[old])
    rule = _rule(org_a, admin_profile, actions=[action], object_key=key)
    ctx = RunContext(org_a, rule, record, adapter_for(org_a, key), admin_profile)

    planned = plan_action(ctx, 0, action)
    assert planned.text.startswith("Would add the tag VIP and remove the tag Old on ")
    assert _names(record) == ["Kept", "Old"]

    done = planned.apply()
    assert done.startswith("Added the tag VIP and removed the tag Old on ")
    assert _names(record) == ["Kept", "VIP"]


def test_a_step_with_nothing_to_change_is_skipped(org_a, admin_profile, ticket):
    vip, old = _tag(org_a, "VIP"), _tag(org_a, "Old")
    ticket.tags.add(vip)
    action = _tags(add=[vip], remove=[old])
    rule = _rule(org_a, admin_profile, actions=[action])
    ctx = RunContext(org_a, rule, ticket, adapter_for(org_a, "ticket"), admin_profile)

    with pytest.raises(StepSkipped) as skipped:
        plan_action(ctx, 0, action)

    assert skipped.value.text == "Its tags are already like this"


def test_a_later_tag_step_sees_what_an_earlier_one_did(
    org_a, admin_profile, ticket, commit
):
    vip = _tag(org_a, "VIP")
    _rule(org_a, admin_profile, actions=[_tags(add=[vip]), _tags(remove=[vip])])

    with commit():
        _comment(ticket)

    [run] = _runs(org_a)
    assert [step["status"] for step in run.steps] == [DONE, DONE]
    assert _names(ticket) == []


def test_trying_a_tag_rule_writes_nothing(org_a, admin_profile, ticket):
    rule = _rule(org_a, admin_profile, actions=[_tags(add=[_tag(org_a, "VIP")])])

    [step] = try_rule(rule, ticket)

    assert step["text"] == "Would add the tag VIP on Login broken"
    assert _names(ticket) == []


def test_a_failed_step_takes_the_tags_back(org_a, admin_profile, ticket, commit):
    vip = _tag(org_a, "VIP")
    clear_name = {
        "type": "set_field",
        "target": "record",
        "field": "name",
        "value": None,
    }
    _rule(org_a, admin_profile, actions=[_tags(add=[vip]), clear_name])

    with commit():
        _comment(ticket)

    [run] = _runs(org_a)
    assert run.status == FAILED
    assert _names(ticket) == []


def test_an_owner_who_may_not_edit_the_record_changes_no_tags(
    org_a, user_profile, ticket
):
    vip = _tag(org_a, "VIP")
    adapter = adapter_for(org_a, "ticket")

    errors = adapter.write(ticket, {}, user_profile, add_tags=[vip])

    assert errors == {"detail": ["Cannot edit this ticket."]}
    assert _names(ticket) == []


@pytest.mark.parametrize(
    ("change", "path"),
    [
        (lambda t: {"add": [], "remove": []}, "actions[0].add"),
        (lambda t: {"add": "x"}, "actions[0].add"),
        (lambda t: {"remove": None}, "actions[0].remove"),
        (lambda t: {"add": [t["other_org"]]}, "actions[0].add"),
        (lambda t: {"add": [t["archived"]]}, "actions[0].add"),
        (lambda t: {"remove": [t["archived"]]}, "actions[0].remove"),
        (lambda t: {"add": [t["vip"].upper()]}, "actions[0].add"),
        (lambda t: {"add": [t["vip"], t["vip"]]}, "actions[0].add"),
        (lambda t: {"add": [t["vip"]], "remove": [t["vip"]]}, "actions[0].remove"),
        (lambda t: {"add": [t["vip"]], "extra": 1}, "actions[0]"),
        (lambda t: {"add": [t["vip"]]}, None),
        (lambda t: {"remove": [t["vip"]]}, None),
    ],
)
def test_which_tag_steps_are_accepted(org_a, org_b, change, path):
    with rls_org(org_b):
        other = _tag(org_b, "Theirs")
    tags = {
        "vip": str(_tag(org_a, "VIP").pk),
        "archived": str(_tag(org_a, "Gone", is_active=False).pk),
        "other_org": str(other.pk),
    }
    action = {"type": "change_tags", "add": [], "remove": [], **change(tags)}
    rule = {"object_key": "ticket", "trigger": _on("created"), "actions": [action]}

    assert list(validate_rule(org_a, rule)) == ([path] if path else [])


def test_an_object_without_tags_refuses_the_step(org_a):
    vip = _tag(org_a, "VIP")
    rule = {
        "object_key": "ticket",
        "trigger": _on("created"),
        "actions": [_tags(add=[vip])],
    }

    with patch("automation.adapters.tickets.TicketAdapter.has_tags", False):
        assert list(validate_rule(org_a, rule)) == ["actions[0].type"]


def test_the_api_saves_a_reply_rule_that_changes_tags(admin_client, org_a):
    vip = _tag(org_a, "VIP")
    body = {
        "name": "Waiting on us",
        "object_key": "ticket",
        "trigger": _on(CUSTOMER_REPLIED),
        "actions": [_tags(add=[vip])],
        "is_active": True,
    }

    response = admin_client.post(RULES, body, format="json")

    assert response.status_code == 201, response.content
    assert response.json()["actions"] == body["actions"]


def test_the_catalogue_lists_reply_triggers_and_active_tags(admin_client, org_a, org_b):
    vip = _tag(org_a, "VIP")
    _tag(org_a, "Gone", is_active=False)
    with rls_org(org_b):
        _tag(org_b, "Theirs")

    body = admin_client.get(f"{BASE}catalogue/").json()

    assert body["tags"] == [{"id": str(vip.pk), "name": "VIP"}]
    assert "change_tags" in body["actions"]
    objects = {o["key"]: o for o in body["objects"]}
    assert all(objects[key]["has_tags"] for key in OBJECTS)
    assert objects["ticket"]["events"] == [
        {"key": "customer_replied", "label": "gets a customer reply"},
        {"key": "agent_replied", "label": "gets an agent reply"},
    ]
    assert objects["deal"]["events"] == []


def test_merging_a_tag_moves_the_rules_that_use_it(
    admin_client, org_a, org_b, admin_profile, profile_b
):
    old, new, other = (_tag(org_a, name) for name in ("Old", "New", "Other"))
    moved = _rule(org_a, admin_profile, actions=[URGENT, _tags([other, old])])
    both = _rule(org_a, admin_profile, actions=[_tags([old, new])])
    swap = _rule(org_a, admin_profile, actions=[_tags([new], [old])])
    untouched = _rule(org_a, admin_profile, actions=[_tags([other])])

    response = admin_client.post(
        f"/api/tags/{old.pk}/merge/", {"into": str(new.pk)}, format="json"
    )

    assert response.status_code == 200, response.content
    for rule in (moved, both, swap, untouched):
        rule.refresh_from_db()
        assert (
            validate_rule(
                org_a,
                {
                    "object_key": "ticket",
                    "trigger": rule.trigger,
                    "actions": rule.actions,
                },
            )
            == {}
        )
    assert moved.actions == [URGENT, _tags([other, new])]
    assert both.actions == [_tags([new])]
    assert swap.actions == [_tags([new])]
    assert untouched.actions == [_tags([other])]


def test_an_ingested_reply_is_recorded_even_with_no_rule(org_a, mailbox, commit):
    with commit():
        ingest(_email("a@example.com"), mailbox)
        ingest(_email("b@example.com", in_reply_to="a@example.com"), mailbox)

    assert EmailMessage.objects.filter(org=org_a).count() == 2
    assert _runs(org_a) == []

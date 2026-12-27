"""An estimate that matches an approval rule is not sent, or turned into an
invoice, until every matching rule is approved at the estimate's prices."""

from decimal import Decimal

import pytest
from django.core import mail
from django.utils import timezone

from accounts.models import Account
from common.models import Notification, Profile, Teams
from common.tests.export_personas import make_personas, stamp_creator
from invoices import tasks
from invoices.models import (
    Estimate,
    EstimateApproval,
    EstimateApprovalRule,
    EstimateLineItem,
    Invoice,
)

ESTIMATES = "/api/invoices/estimates/"
RULES = "/api/invoices/approval-rules/"
APPROVALS = "/api/invoices/approvals/"

pytestmark = pytest.mark.django_db


@pytest.fixture
def people(org_a):
    return make_personas(org_a)


def _estimate(org, creator, *, price="1000", line_discount="0", **fields):
    estimate = Estimate.objects.create(
        org=org,
        account=Account.objects.create(name=f"Acme {Account.objects.count()}", org=org),
        title="Website",
        client_name="Nora",
        client_email="nora@client.example",
        **{"currency": "USD", **fields},
    )
    EstimateLineItem.objects.create(
        estimate=estimate,
        org=org,
        name="Design",
        unit_price=Decimal(price),
        discount_type="PERCENTAGE",
        discount_value=Decimal(line_discount),
    )
    estimate.save()
    return stamp_creator(Estimate, estimate, creator.user)


def _rule(org, name="Big discounts", **fields):
    approvers = fields.pop("approvers", [])
    rule = EstimateApprovalRule.objects.create(org=org, name=name, **fields)
    rule.approvers.set(approvers)
    return rule


def _send(person, estimate):
    return person.client().post(f"{ESTIMATES}{estimate.pk}/send/")


def _request(person, estimate, **body):
    return person.client().post(
        f"{ESTIMATES}{estimate.pk}/request-approval/", body, format="json"
    )


def _decide(person, approval, verb, **body):
    return person.client().post(
        f"{APPROVALS}{approval.pk}/{verb}/", body, format="json"
    )


def _status(estimate):
    return Estimate.objects.get(pk=estimate.pk).status


# --- the gate -------------------------------------------------------------


def test_without_a_rule_an_estimate_is_sent_as_before(org_a, people):
    estimate = _estimate(org_a, people["creator"])
    assert _send(people["creator"], estimate).status_code == 200
    assert _status(estimate) == "Sent"


def test_a_matching_rule_holds_the_send_until_approved(org_a, people):
    _rule(org_a, min_discount_percent=20)
    creator, admin = people["creator"], people["admin"]
    estimate = _estimate(org_a, creator, line_discount="25")

    refused = _send(creator, estimate)
    assert refused.status_code == 400
    assert "Big discounts" in refused.data["message"]
    assert _status(estimate) == "Draft"
    assert mail.outbox == []

    assert _request(creator, estimate, note="Long client").status_code == 201
    assert _send(creator, estimate).status_code == 400

    approval = EstimateApproval.objects.get()
    assert _decide(admin, approval, "approve").status_code == 200
    assert _send(creator, estimate).status_code == 200
    assert _status(estimate) == "Sent"


def test_an_admin_is_held_too(org_a, people):
    _rule(org_a)
    estimate = _estimate(org_a, people["creator"])
    assert _send(people["admin"], estimate).status_code == 400


@pytest.mark.parametrize(
    ("line", "document", "held"),
    [("19.99", "0", False), ("20", "0", True), ("0", "20", True), ("10", "12", True)],
)
def test_the_discount_counts_lines_and_document_together(
    org_a, people, line, document, held
):
    _rule(org_a, min_discount_percent=20)
    estimate = _estimate(
        org_a,
        people["creator"],
        line_discount=line,
        discount_type="PERCENTAGE",
        discount_value=Decimal(document),
    )
    assert _send(people["creator"], estimate).status_code == (400 if held else 200)


@pytest.mark.parametrize(
    ("price", "currency", "held"),
    [("999", "USD", False), ("1000", "USD", True), ("5000", "EUR", False)],
)
def test_a_total_is_compared_in_its_own_currency(org_a, people, price, currency, held):
    _rule(org_a, min_total=1000, currency="USD")
    estimate = _estimate(org_a, people["creator"], price=price, currency=currency)
    assert _send(people["creator"], estimate).status_code == (400 if held else 200)


def test_a_rule_with_both_conditions_needs_both(org_a, people):
    _rule(org_a, min_discount_percent=20, min_total=1000, currency="USD")
    small = _estimate(org_a, people["creator"], price="100", line_discount="50")
    large = _estimate(org_a, people["creator"], price="9000", line_discount="50")
    assert _send(people["creator"], small).status_code == 200
    assert _send(people["creator"], large).status_code == 400


def test_an_inactive_rule_and_another_orgs_rule_hold_nothing(org_a, org_b, people):
    _rule(org_a, is_active=False)
    _rule(org_b)
    assert (
        _send(people["creator"], _estimate(org_a, people["creator"])).status_code == 200
    )


def test_an_estimate_with_nothing_on_it_has_no_discount(org_a, people):
    _rule(org_a, min_discount_percent=1)
    estimate = _estimate(org_a, people["creator"], price="0")
    assert _send(people["creator"], estimate).status_code == 200


def test_every_matching_rule_must_be_approved(org_a, people):
    _rule(org_a, name="Discount", min_discount_percent=20)
    _rule(org_a, name="Size", min_total=100, currency="USD")
    creator, admin = people["creator"], people["admin"]
    estimate = _estimate(org_a, creator, line_discount="25")
    assert len(_request(creator, estimate).data["approvals"]) == 2

    first, second = EstimateApproval.objects.all()
    _decide(admin, first, "approve")
    still = _send(creator, estimate)
    assert still.status_code == 400
    assert second.rule.name in still.data["message"]
    assert first.rule.name not in still.data["message"]
    _decide(admin, second, "approve")
    assert _send(creator, estimate).status_code == 200


def test_an_estimate_already_sent_can_be_sent_again(org_a, people):
    estimate = _estimate(org_a, people["creator"])
    _send(people["creator"], estimate)
    _rule(org_a)
    assert _send(people["creator"], estimate).status_code == 200


# --- turning it into an invoice -------------------------------------------


@pytest.mark.parametrize("status", ["Draft", "Expired"])
def test_an_unsent_estimate_is_not_invoiced_around_the_rule(org_a, people, status):
    _rule(org_a)
    creator = people["creator"]
    estimate = _estimate(org_a, creator)
    Estimate.objects.filter(pk=estimate.pk).update(status=status)
    url = f"{ESTIMATES}{estimate.pk}/convert/"

    assert creator.client().post(url).status_code == 400
    assert not Invoice.objects.exists()

    _request(creator, estimate)
    _decide(people["admin"], EstimateApproval.objects.get(), "approve")
    assert creator.client().post(url).status_code == 201


def test_a_sent_estimate_is_invoiced_as_before(org_a, people):
    estimate = _estimate(org_a, people["creator"])
    Estimate.objects.filter(pk=estimate.pk).update(
        status="Accepted", sent_at=timezone.now()
    )
    _rule(org_a)
    res = people["creator"].client().post(f"{ESTIMATES}{estimate.pk}/convert/")
    assert res.status_code == 201


# --- a change after the approval ------------------------------------------


def _reprice(estimate, price):
    EstimateLineItem.objects.filter(estimate=estimate).update(unit_price=Decimal(price))


def test_new_prices_need_a_new_approval(org_a, people):
    _rule(org_a)
    creator, admin = people["creator"], people["admin"]
    estimate = _estimate(org_a, creator)
    _request(creator, estimate)
    _decide(admin, EstimateApproval.objects.get(), "approve")

    _reprice(estimate, "1")
    assert _send(creator, estimate).status_code == 400
    assert _request(creator, estimate).status_code == 201


def test_editing_the_title_keeps_the_approval(org_a, people):
    _rule(org_a)
    creator = people["creator"]
    estimate = _estimate(org_a, creator)
    _request(creator, estimate)
    _decide(people["admin"], EstimateApproval.objects.get(), "approve")
    res = creator.client().put(
        f"{ESTIMATES}{estimate.pk}/", {"title": "Site", "notes": "Hi"}, format="json"
    )
    assert res.status_code == 200
    assert _send(creator, estimate).status_code == 200


def test_a_request_for_old_prices_cannot_be_approved(org_a, people):
    _rule(org_a)
    creator, admin = people["creator"], people["admin"]
    estimate = _estimate(org_a, creator)
    _request(creator, estimate)
    old = EstimateApproval.objects.get()
    _reprice(estimate, "1")

    row = admin.client().get(APPROVALS).data["approvals"][0]
    assert (row["is_current"], row["can_act"]) == (False, False)
    assert _decide(admin, old, "approve").status_code == 409

    _request(creator, estimate)
    old.refresh_from_db()
    assert old.state == "cancelled"
    new = EstimateApproval.objects.get(state="pending")
    assert _decide(admin, new, "approve").status_code == 200


# --- asking ---------------------------------------------------------------


def test_asking_twice_makes_one_request(org_a, people):
    _rule(org_a)
    estimate = _estimate(org_a, people["creator"])
    _request(people["creator"], estimate)
    assert _request(people["creator"], estimate).status_code == 400
    assert EstimateApproval.objects.count() == 1


def test_asking_when_nothing_matches_is_refused(org_a, people):
    estimate = _estimate(org_a, people["creator"])
    assert _request(people["creator"], estimate).status_code == 400


def test_asking_about_a_hidden_estimate_is_a_404(org_a, org_b, people):
    _rule(org_a)
    estimate = _estimate(org_a, people["creator"])
    assert _request(people["unrelated"], estimate).status_code == 404
    assert not EstimateApproval.objects.exists()


def test_asking_when_nobody_else_can_approve_says_so(org_a, people):
    Profile.objects.filter(pk=people["superuser"].profile.pk).update(is_active=False)
    _rule(org_a)
    admin = people["admin"]
    res = _request(admin, _estimate(org_a, admin))
    assert res.status_code == 400
    assert "Nobody else can approve" in res.data["message"]
    assert not EstimateApproval.objects.exists()


def test_a_rejected_estimate_can_be_asked_about_again(org_a, people):
    _rule(org_a)
    creator, admin = people["creator"], people["admin"]
    estimate = _estimate(org_a, creator)
    _request(creator, estimate)
    assert _decide(admin, EstimateApproval.objects.get(), "reject").status_code == 400
    res = _decide(admin, EstimateApproval.objects.get(), "reject", reason="Too low")
    assert res.status_code == 200
    assert _send(creator, estimate).status_code == 400
    assert _request(creator, estimate).status_code == 201


# --- deciding -------------------------------------------------------------


def test_who_may_decide(org_a, people):
    named = people["assignee"]
    _rule(org_a, approvers=[named.profile])
    creator = people["creator"]
    estimate = _estimate(org_a, creator)
    _request(creator, estimate)
    approval = EstimateApproval.objects.get()

    assert _decide(people["unrelated"], approval, "approve").status_code == 404
    assert _decide(creator, approval, "approve").status_code == 403
    assert _decide(named, approval, "approve", note="Fine").status_code == 200
    assert _decide(named, approval, "reject", reason="No").status_code == 400
    approval.refresh_from_db()
    assert (approval.state, approval.approver) == ("approved", named.profile)
    assert approval.decision_note == "Fine"


@pytest.mark.parametrize("verb", ["approve", "reject"])
def test_nobody_decides_their_own_request(org_a, people, verb):
    _rule(org_a)
    admin = people["admin"]
    _request(admin, _estimate(org_a, admin))
    res = _decide(admin, EstimateApproval.objects.get(), verb, reason="x")
    assert res.status_code == 403


def test_a_manager_decides_for_their_team_only(org_a, people):
    manager = people["assignee"]
    Profile.objects.filter(pk=manager.profile.pk).update(role="MANAGER")
    manager.profile.refresh_from_db()
    team = Teams.objects.create(name="Sales", org=org_a)
    team.users.add(manager.profile, people["creator"].profile)
    _rule(org_a, approver_role="MANAGER")

    _request(people["creator"], _estimate(org_a, people["creator"]))
    inside = EstimateApproval.objects.get()
    assert _decide(manager, inside, "approve").status_code == 200

    outside = _request(people["unrelated"], _estimate(org_a, people["unrelated"]))
    assert outside.status_code == 400


def test_an_integration_cannot_approve(org_a, people):
    _rule(org_a)
    _request(people["creator"], _estimate(org_a, people["creator"]))
    approval = EstimateApproval.objects.get()
    app = people["admin"].profile
    assert approval.can_be_acted_on_by(app)
    app.is_app = True
    assert not approval.can_be_acted_on_by(app)


def test_only_the_requester_or_an_admin_cancels(org_a, people):
    named = people["assignee"]
    _rule(org_a, approvers=[named.profile])
    _request(people["creator"], _estimate(org_a, people["creator"]))
    approval = EstimateApproval.objects.get()
    assert _decide(named, approval, "cancel").status_code == 403
    assert _decide(people["creator"], approval, "cancel").status_code == 200
    assert _decide(people["admin"], approval, "approve").status_code == 400


def test_another_org_sees_and_decides_nothing(org_a, org_b, people, org_b_client):
    _rule(org_a)
    _request(people["creator"], _estimate(org_a, people["creator"]))
    approval = EstimateApproval.objects.get()
    assert org_b_client.get(APPROVALS).data["approvals"] == []
    assert org_b_client.get(RULES).data["rules"] == []
    assert org_b_client.post(f"{APPROVALS}{approval.pk}/approve/").status_code == 404
    assert org_b_client.put(f"{RULES}{approval.rule_id}/", {}).status_code == 404


# --- the queue and the estimate list --------------------------------------


def test_the_queue_shows_each_person_their_own_part(org_a, people):
    named = people["assignee"]
    _rule(org_a, approvers=[named.profile])
    creator = people["creator"]
    _request(creator, _estimate(org_a, creator, line_discount="25"), note="Please")

    def rows(who, **params):
        return people[who].client().get(APPROVALS, params).data["approvals"]

    assert rows("unrelated") == []
    (mine,) = rows("creator")
    assert (mine["can_act"], mine["can_cancel"], mine["note"]) == (
        False,
        True,
        "Please",
    )
    (theirs,) = rows("assignee", mine="true")
    assert (theirs["can_act"], theirs["can_cancel"]) == (True, False)
    # Not on their list of estimates, so the figures to decide on are here.
    assert theirs["estimate"]["can_open"] is False
    assert theirs["estimate"]["discount_percent"] == "25.0"
    assert theirs["estimate"]["total_amount"] == "750.00"
    assert rows("creator", mine="true") == []
    assert rows("creator", state="approved") == []


def test_the_estimate_list_says_where_each_draft_stands(org_a, people):
    creator, admin = people["creator"], people["admin"]
    estimate = _estimate(org_a, creator)

    def standing():
        return creator.client().get(ESTIMATES).data["results"][0]["approval"]

    assert standing() is None
    _rule(org_a)
    assert standing()["state"] == "needed"
    _request(creator, estimate)
    assert standing()["state"] == "pending"
    _decide(admin, EstimateApproval.objects.get(), "reject", reason="Too low")
    assert standing()["state"] == "rejected"
    assert standing()["rules"][0]["reason"] == "Too low"
    _request(creator, estimate)
    _decide(admin, EstimateApproval.objects.get(state="pending"), "approve")
    assert standing()["state"] == "approved"
    _send(creator, estimate)
    assert standing() is None


def test_the_estimate_list_costs_the_same_however_many_drafts(org_a, people):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    _rule(org_a)
    client = people["creator"].client()

    def queries():
        with CaptureQueriesContext(connection) as seen:
            assert client.get(ESTIMATES).status_code == 200
        return len(seen)

    _estimate(org_a, people["creator"])
    client.get(ESTIMATES)
    one = queries()
    for _ in range(4):
        _estimate(org_a, people["creator"])
    assert queries() == one


# --- rules ----------------------------------------------------------------


def test_only_an_admin_writes_rules_and_a_member_reads_them(org_a, people):
    member, admin = people["creator"].client(), people["admin"].client()
    body = {"name": "Discounts", "min_discount_percent": "20"}
    assert member.post(RULES, body, format="json").status_code == 403
    made = admin.post(RULES, body, format="json")
    assert made.status_code == 201
    url = f"{RULES}{made.data['id']}/"
    assert member.put(url, {"name": "x"}, format="json").status_code == 403
    assert member.delete(url).status_code == 403
    listed = member.get(RULES).data
    assert [r["name"] for r in listed["rules"]] == ["Discounts"]
    assert listed["totals"] == {"count": 1, "active": 1, "pending": 0}


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"min_discount_percent": "0"}, "min_discount_percent"),
        ({"min_discount_percent": "101"}, "min_discount_percent"),
        ({"min_total": "0", "currency": "USD"}, "min_total"),
        ({"min_total": "500"}, "currency"),
        ({"name": ""}, "name"),
    ],
)
def test_a_rule_that_cannot_work_is_refused(org_a, people, body, field):
    res = people["admin"].client().post(RULES, {"name": "R", **body}, format="json")
    assert res.status_code == 400
    assert field in res.data["errors"]


def test_a_rule_cannot_name_somebody_outside_the_org(org_a, people, profile_b):
    client = people["admin"].client()
    body = {"name": "R", "approver_ids": [str(profile_b.pk)]}
    assert client.post(RULES, body, format="json").status_code == 400
    rule = _rule(org_a)
    body = {"approver_ids": [str(profile_b.pk)]}
    assert client.put(f"{RULES}{rule.pk}/", body, format="json").status_code == 400


def test_clearing_the_total_clears_its_currency(org_a, people):
    rule = _rule(org_a, min_total=500, currency="USD")
    res = (
        people["admin"]
        .client()
        .put(f"{RULES}{rule.pk}/", {"min_total": None}, format="json")
    )
    assert (res.data["min_total"], res.data["currency"]) == (None, "")


def test_a_used_rule_is_turned_off_and_an_unused_one_deleted(org_a, people):
    admin = people["admin"].client()
    used, unused = _rule(org_a), _rule(org_a, is_active=False)
    _request(people["creator"], _estimate(org_a, people["creator"]))
    res = admin.delete(f"{RULES}{used.pk}/")
    assert (res.status_code, res.data["is_active"]) == (200, False)
    assert admin.delete(f"{RULES}{unused.pk}/").status_code == 204


# --- telling people -------------------------------------------------------


@pytest.fixture
def email_at_once(monkeypatch):
    task = tasks.send_estimate_approval_email
    monkeypatch.setattr(task, "delay", lambda *args: task(*args))


def test_approvers_are_told_once_and_the_requester_hears_back(
    org_a, people, email_at_once, django_capture_on_commit_callbacks
):
    _rule(org_a, name="One")
    _rule(org_a, name="Two")
    creator, admin = people["creator"], people["admin"]
    estimate = _estimate(org_a, creator)

    with django_capture_on_commit_callbacks(execute=True):
        _request(creator, estimate, note="Please")
    told = Notification.objects.filter(verb="estimate.approval_requested")
    assert {n.recipient for n in told} == {admin.profile, people["superuser"].profile}
    assert told.count() == 2
    assert sorted(m.to[0] for m in mail.outbox) == [
        admin.user.email,
        people["superuser"].user.email,
    ]
    assert "Please" in mail.outbox[0].body

    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        approval = EstimateApproval.objects.first()
        _decide(admin, approval, "reject", reason="Too low")
    heard = Notification.objects.get(verb="estimate.approval_rejected")
    assert heard.recipient == creator.profile
    assert [m.to for m in mail.outbox] == [[creator.user.email]]
    assert "Too low" in mail.outbox[0].body


def test_an_approval_is_told_to_the_requester(
    org_a, people, email_at_once, django_capture_on_commit_callbacks
):
    _rule(org_a)
    _request(people["creator"], _estimate(org_a, people["creator"]))
    with django_capture_on_commit_callbacks(execute=True):
        _decide(people["admin"], EstimateApproval.objects.get(), "approve")
    heard = Notification.objects.get(verb="estimate.approval_approved")
    assert heard.recipient == people["creator"].profile
    assert len(mail.outbox) == 1

"""A closed ticket cannot be moved into an approval rule it was never approved by."""

import pytest

from cases.approvals import Approval, ApprovalRule
from cases.models import Case
from common.models import Teams

pytestmark = pytest.mark.django_db


@pytest.fixture
def case(org_a, admin_user):
    return Case.objects.create(
        name="Refund", status="New", priority="Urgent", org=org_a, created_by=admin_user
    )


def _patch(client, case, **body):
    return client.patch(f"/api/cases/{case.pk}/", body, format="json")


def _rule(org, **match):
    return ApprovalRule.objects.create(name="Gate", org=org, **match)


def test_moving_out_closing_and_moving_back_is_refused(admin_client, org_a, case):
    _rule(org_a, match_priority="Urgent")
    assert _patch(admin_client, case, status="Closed").status_code == 400
    assert _patch(admin_client, case, priority="Low").status_code == 200
    assert _patch(admin_client, case, status="Closed").status_code == 200
    back = _patch(admin_client, case, priority="Urgent")
    assert back.status_code == 400
    assert "approval" in str(back.json()).lower()
    case.refresh_from_db()
    assert case.priority == "Low"


def test_the_same_through_a_team(admin_client, org_a, case):
    team = Teams.objects.create(name="Finance", org=org_a)
    _rule(org_a, match_team=team)
    assert _patch(admin_client, case, status="Closed").status_code == 200
    assert _patch(admin_client, case, teams=[str(team.pk)]).status_code == 400
    assert not case.teams.exists()


def test_an_approved_one_may_move_back(admin_client, org_a, case, admin_profile):
    rule = _rule(org_a, match_priority="Urgent")
    Approval.objects.create(
        org=org_a, case=case, rule=rule, requested_by=admin_profile, state="approved"
    )
    _patch(admin_client, case, priority="Low")
    _patch(admin_client, case, status="Closed")
    assert _patch(admin_client, case, priority="Urgent").status_code == 200


def test_ordinary_edits_of_a_closed_ticket_go_on(admin_client, org_a, case):
    Case.objects.filter(pk=case.pk).update(status="Closed", closed_on="2026-01-01")
    _rule(org_a, match_priority="Urgent")
    assert _patch(admin_client, case, name="Refund done").status_code == 200
    assert _patch(admin_client, case, priority="Urgent").status_code == 200
    assert _patch(admin_client, case, priority="Low").status_code == 200


def test_the_same_in_bulk(admin_client, org_a, case):
    Case.objects.filter(pk=case.pk).update(
        status="Closed", closed_on="2026-01-01", priority="Low"
    )
    _rule(org_a, match_priority="Urgent")
    response = admin_client.post(
        "/api/cases/bulk/update/",
        {"ids": [str(case.pk)], "fields": {"priority": "Urgent"}},
        format="json",
    )
    assert response.status_code == 200, response.content
    case.refresh_from_db()
    assert case.priority == "Low"


@pytest.mark.parametrize("method", ["patch", "put"])
@pytest.mark.parametrize(
    "spell",
    [str, lambda pk: str(pk).upper(), lambda pk: pk.hex, lambda pk: f"{{{pk}}}"],
    ids=["usual", "uppercase", "no hyphens", "braces"],
)
def test_a_team_rule_holds_however_the_id_is_spelled(
    admin_client, org_a, case, spell, method
):
    team = Teams.objects.create(name="Finance", org=org_a)
    case.teams.add(team)
    _rule(org_a, match_team=team)
    response = getattr(admin_client, method)(
        f"/api/cases/{case.pk}/",
        {
            "name": "Refund",
            "priority": "Urgent",
            "status": "Closed",
            "teams": [spell(team.pk)],
        },
        format="json",
    )
    assert response.status_code == 400, response.content
    assert "approval" in str(response.json()).lower()
    case.refresh_from_db()
    assert case.status == "New"


def test_a_team_rule_holds_in_bulk_however_the_id_is_spelled(admin_client, org_a, case):
    team = Teams.objects.create(name="Finance", org=org_a)
    case.teams.add(team)
    _rule(org_a, match_team=team)
    admin_client.post(
        "/api/cases/bulk/update/",
        {
            "ids": [str(case.pk)],
            "fields": {"status": "Closed", "teams": [str(team.pk).upper()]},
        },
        format="json",
    )
    case.refresh_from_db()
    assert case.status == "New"

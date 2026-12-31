"""Steps a deal has to finish before it leaves a stage (`opportunity.steps`)."""

import uuid

import pytest
from crum import set_current_request
from django.db import connection
from django.test.utils import CaptureQueriesContext

from opportunity.models import DealPipeline, DealStage, DealStepDone, Opportunity

pytestmark = pytest.mark.django_db

A, B, C = (str(uuid.UUID(int=n)) for n in (1, 2, 3))


@pytest.fixture
def pipeline(org_a):
    """Two steps in Qualification, one in Proposal."""
    pipeline = DealPipeline.default_for(org_a)
    for code, steps in (
        ("QUALIFICATION", [(A, "Budget confirmed"), (B, "Demo given")]),
        ("PROPOSAL", [(C, "Quote sent")]),
    ):
        stage = pipeline.stages.get(code=code)
        stage.steps = [{"id": pk, "label": label} for pk, label in steps]
        stage.save()
    return pipeline


@pytest.fixture
def deal(org_a, pipeline, regular_user):
    return Opportunity.objects.create(
        org=org_a,
        name="Deal",
        stage="QUALIFICATION",
        amount=100,
        closed_on="2027-01-31",
        created_by=regular_user,
    )


def tick(deal, *steps):
    for step in steps:
        DealStepDone.objects.create(org=deal.org, deal=deal, step=step)


def move(client, deal, stage):
    return client.patch(
        f"/api/opportunities/{deal.id}/move/",
        {"column_id": stage},
        content_type="application/json",
    )


def put(client, deal, step, done=True):
    return client.put(
        f"/api/opportunities/{deal.id}/steps/{step}/", {"done": done}, format="json"
    )


def stage_url(pipeline, code):
    return f"/api/opportunities/stages/{pipeline.stages.get(code=code).id}/"


class TestMoving:
    def test_a_move_on_says_what_is_left(self, user_client, deal):
        tick(deal, A)
        response = move(user_client, deal, "PROPOSAL")
        assert response.status_code == 400
        said = "Before Proposal, finish: Demo given."
        assert response.json()["message"] == said
        assert response.json()["errors"] == {"stage": [said]}
        deal.refresh_from_db()
        assert deal.stage == "QUALIFICATION"

        tick(deal, B)
        assert move(user_client, deal, "PROPOSAL").status_code == 200

    def test_an_admin_is_held_to_them_too(self, admin_client, deal):
        assert move(admin_client, deal, "PROPOSAL").status_code == 400

    @pytest.mark.parametrize("target", ["NEGOTIATION", "CLOSED_WON"])
    def test_a_skipped_stage_counts(self, user_client, deal, target):
        tick(deal, A, B)
        response = move(user_client, deal, target)
        assert response.status_code == 400
        assert "finish: Quote sent (Proposal)." in response.json()["message"]
        tick(deal, C)
        assert move(user_client, deal, target).status_code == 200

    def test_winning_needs_every_step_wherever_won_is_listed(
        self, user_client, deal, pipeline
    ):
        pipeline.stages.filter(code="CLOSED_WON").update(order=0)
        assert move(user_client, deal, "CLOSED_WON").status_code == 400

    @pytest.mark.parametrize("target", ["PROSPECTING", "CLOSED_LOST"])
    def test_going_back_or_losing_is_never_held_up(self, user_client, deal, target):
        assert move(user_client, deal, target).status_code == 200

    def test_a_reopened_deal_is_not_held_up(self, user_client, deal):
        Opportunity.objects.filter(pk=deal.pk).update(stage="CLOSED_LOST")
        assert move(user_client, deal, "NEGOTIATION").status_code == 200

    def test_another_pipeline_is_not_held_up(self, user_client, deal, org_a):
        other = DealPipeline.objects.create(org=org_a, name="Renewals")
        other.seed_stages()
        response = user_client.patch(
            f"/api/opportunities/{deal.id}/",
            {"pipeline": str(other.id), "stage": "PROPOSAL"},
            format="json",
        )
        assert response.status_code == 200, response.json()

    def test_the_form_is_held_to_them(self, user_client, deal):
        url = f"/api/opportunities/{deal.id}/"
        response = user_client.patch(url, {"stage": "PROPOSAL"}, format="json")
        assert response.status_code == 400
        assert response.json()["errors"]["stage"]
        # An edit that stays in the stage is nobody's business here.
        assert user_client.patch(url, {"name": "New"}, format="json").status_code == 200

    def test_a_bulk_move_leaves_those_out(self, user_client, deal, org_a, regular_user):
        ready = Opportunity.objects.create(
            org=org_a, name="Ready", stage="QUALIFICATION", created_by=regular_user
        )
        tick(ready, A, B)
        response = user_client.post(
            "/api/opportunities/bulk/update/",
            {"ids": [str(deal.id), str(ready.id)], "fields": {"stage": "PROPOSAL"}},
            format="json",
        )
        assert response.status_code == 200, response.json()
        assert "Demo given" in str(response.json())
        stages = dict(Opportunity.objects.values_list("name", "stage"))
        assert stages == {"Deal": "QUALIFICATION", "Ready": "PROPOSAL"}

    def test_a_move_with_nobody_to_tell_goes_through(self, deal):
        set_current_request(None)
        deal.stage = "PROPOSAL"
        deal.save()
        assert Opportunity.objects.get(pk=deal.pk).stage == "PROPOSAL"


class TestTicking:
    def test_on_and_off_says_who_and_when(self, user_client, deal, regular_user):
        first, second = put(user_client, deal, A).json()["steps"]
        assert (first["done"], second["done"]) == (True, False)
        assert first["done_by"] == (regular_user.name or regular_user.email)
        assert first["done_at"] and second["done_at"] is None
        # Twice is the same as once.
        assert put(user_client, deal, A).status_code == 200
        assert DealStepDone.objects.count() == 1

        detail = user_client.get(f"/api/opportunities/{deal.id}/").json()
        assert [s["done"] for s in detail["steps"]] == [True, False]
        assert not put(user_client, deal, A, False).json()["steps"][0]["done"]
        assert not DealStepDone.objects.exists()

    def test_only_steps_of_the_stage_it_is_in(self, user_client, deal):
        assert put(user_client, deal, C).status_code == 404
        assert put(user_client, deal, uuid.uuid4()).status_code == 404

    def test_a_hidden_deal_and_another_org_are_404(
        self, user_client, org_b_client, deal, admin_user
    ):
        assert put(org_b_client, deal, A).status_code == 404
        Opportunity.objects.filter(pk=deal.pk).update(created_by=admin_user)
        assert put(user_client, deal, A).status_code == 404
        assert not DealStepDone.objects.exists()

    def test_done_has_to_be_said(self, user_client, deal):
        assert put(user_client, deal, A, "maybe").status_code == 400


class TestSettings:
    def test_a_member_may_not_set_steps(self, user_client, pipeline):
        url = stage_url(pipeline, "PROPOSAL")
        response = user_client.patch(url, {"steps": []}, format="json")
        assert response.status_code == 403

    def test_a_kept_step_keeps_its_ticks(self, admin_client, deal, pipeline):
        tick(deal, A, B)
        sent = [{"label": "Contract read"}, {"id": A, "label": "Budget agreed"}]
        url = stage_url(pipeline, "QUALIFICATION")
        response = admin_client.patch(url, {"steps": sent}, format="json")
        assert response.status_code == 200, response.json()
        new, kept = pipeline.stages.get(code="QUALIFICATION").steps
        assert (kept["id"], kept["label"]) == (A, "Budget agreed")
        assert new["label"] == "Contract read" and new["id"] not in (A, B, C)
        rows = admin_client.get(f"/api/opportunities/{deal.id}/").json()["steps"]
        assert [s["done"] for s in rows] == [False, True]

    def test_an_id_from_elsewhere_or_sent_twice_is_not_kept(
        self, admin_client, pipeline
    ):
        url = stage_url(pipeline, "PROPOSAL")
        sent = [
            {"id": A, "label": "One"},
            {"id": C, "label": "Two"},
            {"id": C, "label": "Three"},
        ]
        assert (
            admin_client.patch(url, {"steps": sent}, format="json").status_code == 200
        )
        ids = [s["id"] for s in pipeline.stages.get(code="PROPOSAL").steps]
        assert ids[0] != A and ids[1] == C and len(set(ids)) == 3

    @pytest.mark.parametrize(
        "steps",
        [
            [{"label": " "}],
            [{"label": "x" * 201}],
            [{"label": "Call"}, {"label": "call"}],
            [{"label": str(n)} for n in range(21)],
            ["Call"],
            "Call",
        ],
    )
    def test_bad_steps_are_refused(self, admin_client, pipeline, steps):
        url = stage_url(pipeline, "PROPOSAL")
        response = admin_client.patch(url, {"steps": steps}, format="json")
        assert response.status_code == 400
        assert pipeline.stages.get(code="PROPOSAL").steps[0]["id"] == C

    def test_an_edit_without_steps_leaves_them(self, admin_client, pipeline):
        url = stage_url(pipeline, "PROPOSAL")
        assert (
            admin_client.patch(url, {"label": "Quote"}, format="json").status_code
            == 200
        )
        assert len(pipeline.stages.get(code="PROPOSAL").steps) == 1

    def test_a_closed_stage_has_none(self, admin_client, pipeline):
        url = stage_url(pipeline, "PROPOSAL")
        assert (
            admin_client.patch(url, {"kind": "lost"}, format="json").status_code == 200
        )
        assert DealStage.objects.get(pipeline=pipeline, code="PROPOSAL").steps == []


def board_cards(client):
    response = client.get("/api/opportunities/kanban/")
    assert response.status_code == 200, response.content
    return {
        card["id"]: card for col in response.json()["columns"] for card in col["items"]
    }


class TestBoardCard:
    def test_counts_the_steps_of_the_stage_it_is_in(self, user_client, deal):
        tick(deal, A, C)
        card = board_cards(user_client)[str(deal.id)]
        assert (card["steps_done"], card["steps_total"]) == (1, 2)

    def test_a_stage_without_steps_has_none(
        self, user_client, deal, org_a, regular_user
    ):
        plain = Opportunity.objects.create(
            org=org_a, name="Plain", stage="PROSPECTING", created_by=regular_user
        )
        card = board_cards(user_client)[str(plain.id)]
        assert (card["steps_done"], card["steps_total"]) == (0, 0)

    def test_a_removed_step_is_not_counted(self, user_client, deal, pipeline):
        tick(deal, A, B)
        stage = pipeline.stages.get(code="QUALIFICATION")
        stage.steps = [step for step in stage.steps if step["id"] != B]
        stage.save()
        card = board_cards(user_client)[str(deal.id)]
        assert (card["steps_done"], card["steps_total"]) == (1, 1)

    def test_a_move_answers_with_the_new_stage_counts(self, user_client, deal):
        tick(deal, A, B)
        response = move(user_client, deal, "PROPOSAL")
        assert response.status_code == 200, response.content
        card = response.json()["opportunity"]
        assert (card["steps_done"], card["steps_total"]) == (0, 1)

    def test_the_counts_cost_no_query_per_card(
        self, user_client, deal, org_a, regular_user
    ):
        tick(deal, A)
        board_cards(user_client)
        with CaptureQueriesContext(connection) as one_card:
            board_cards(user_client)

        for n in range(4):
            more = Opportunity.objects.create(
                org=org_a,
                name=f"Deal {n}",
                stage="QUALIFICATION",
                created_by=regular_user,
            )
            tick(more, A, B)
        with CaptureQueriesContext(connection) as five_cards:
            cards = board_cards(user_client)

        assert sum(card["steps_done"] for card in cards.values()) == 9
        assert len(five_cards) == len(one_card)

"""Lead scoring: who may set the rules, and what each condition scores.

Every condition is checked on a lead it holds for and one it does not, since
the score is worked out in SQL and a condition that never matches is silent.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from automation.limits import MAX_SCORING_RULES
from automation.models import ScoringRule
from common.models import CustomFieldDefinition, Tags
from common.testing import set_modules_off
from conftest import rls_org
from leads.models import Lead

RULES = "/api/automation/scoring-rules/"
REFERRAL = [{"field": "source", "op": "eq", "value": "referral"}]


def _rule(org, conditions=REFERRAL, points=20, **extra):
    with rls_org(org):
        return ScoringRule.objects.create(
            org=org,
            name=extra.pop("name", "Referral"),
            conditions=conditions,
            points=points,
            **extra,
        )


def _body(**changes):
    return {
        "name": "Referral",
        "match": "all",
        "conditions": REFERRAL,
        "points": 20,
        **changes,
    }


def _lead(org, **values):
    with rls_org(org):
        return Lead.objects.create(
            org=org, **{"first_name": "Maria", "status": "assigned", **values}
        )


def _scores(client, query=""):
    body = client.get(f"/api/leads/{query}").json()
    return {
        lead["first_name"]: lead["score"] for lead in body["open_leads"]["open_leads"]
    }


@pytest.mark.django_db
class TestSettingRules:
    def test_an_admin_creates_changes_and_deletes_one(self, admin_client, org_a):
        made = admin_client.post(RULES, _body(), format="json")
        assert made.status_code == 201, made.content
        assert made.json()["problem"] is None
        url = f"{RULES}{made.json()['id']}/"
        assert admin_client.get(url).json()["points"] == 20
        listed = admin_client.get(RULES).json()
        assert len(listed["results"]) == 1
        fields = {field["key"]: field["type"] for field in listed["fields"]}
        assert fields["tags"] == "choice"
        assert fields["days_since_contact"] == "number"
        assert "assigned_to" not in fields
        changed = admin_client.patch(url, {"points": -5}, format="json")
        assert changed.json()["points"] == -5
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
            ({"points": 0}, "points"),
            ({"points": 101}, "points"),
            ({"points": -101}, "points"),
            ({"points": "many"}, "points"),
            ({"name": ""}, "name"),
            ({"match": "some"}, "match"),
            ({"conditions": []}, "conditions"),
            ({"conditions": "x"}, "conditions"),
            ({"conditions": [7]}, "conditions[0]"),
            (
                {"conditions": [{"field": "nope", "op": "eq", "value": "x"}]},
                "conditions[0].field",
            ),
            (
                {"conditions": [{"field": "assigned_to", "op": "empty"}]},
                "conditions[0].field",
            ),
            (
                {"conditions": [{"field": "source", "op": "gt", "value": "x"}]},
                "conditions[0].op",
            ),
            (
                {"conditions": [{"field": "source", "op": "was", "value": "x"}]},
                "conditions[0].op",
            ),
            (
                {"conditions": [{"field": "probability", "op": "gt", "value": 1.5}]},
                "conditions[0].value",
            ),
            (
                {
                    "conditions": [
                        {"field": "opportunity_amount", "op": "gt", "value": "1e30"}
                    ]
                },
                "conditions[0].value",
            ),
            (
                {"conditions": [{"field": "city", "op": "eq", "value": "a\x00"}]},
                "conditions[0].value",
            ),
            (
                {
                    "conditions": [
                        {"field": "days_since_contact", "op": "lt", "value": -1}
                    ]
                },
                "conditions[0].value",
            ),
        ],
    )
    def test_a_bad_rule_is_refused(self, admin_client, changes, path):
        answer = admin_client.post(RULES, _body(**changes), format="json")
        assert answer.status_code == 400, answer.content
        assert path in answer.json()["errors"]

    def test_the_number_of_rules_is_limited(self, admin_client, org_a):
        for _ in range(MAX_SCORING_RULES):
            _rule(org_a)
        answer = admin_client.post(RULES, _body(), format="json")
        assert answer.status_code == 400
        assert ScoringRule.objects.filter(org=org_a).count() == MAX_SCORING_RULES

    def test_the_org_cannot_be_chosen(self, admin_client, org_a, org_b):
        made = admin_client.post(RULES, _body(org=str(org_b.id)), format="json")
        assert ScoringRule.objects.get(pk=made.json()["id"]).org_id == org_a.id

    def test_switched_off_leads_take_no_rule(self, admin_client, org_a):
        set_modules_off(org_a, "leads")
        answer = admin_client.post(RULES, _body(), format="json")
        assert answer.status_code == 400


YESTERDAY = timezone.localdate() - timedelta(days=1)
LONG_AGO = timezone.localdate() - timedelta(days=40)

CONDITIONS = [
    ("city", "eq", "Pune", {"city": "Pune"}, {"city": "Delhi"}),
    ("city", "neq", "Pune", {"city": None}, {"city": "Pune"}),
    ("city", "contains", "un", {"city": "PUNE"}, {"city": None}),
    ("city", "contains", "%", {"city": "50%"}, {"city": "Pune"}),
    ("city", "not_contains", "un", {"city": None}, {"city": "Pune"}),
    ("city", "empty", None, {"city": ""}, {"city": "Pune"}),
    ("city", "not_empty", None, {"city": "Pune"}, {"city": None}),
    ("source", "in", ["call", "email"], {"source": "email"}, {"source": None}),
    ("source", "not_in", ["call"], {"source": None}, {"source": "call"}),
    (
        "opportunity_amount",
        "gt",
        "1000.50",
        {"opportunity_amount": Decimal("1001")},
        {"opportunity_amount": None},
    ),
    (
        "opportunity_amount",
        "lt",
        1000,
        {"opportunity_amount": Decimal("999.99")},
        {"opportunity_amount": None},
    ),
    ("probability", "eq", 50, {"probability": 50}, {"probability": 51}),
    ("close_date", "lt", "2026-01-02", {"close_date": "2026-01-01"}, {}),
    ("days_since_contact", "lt", 7, {"last_contacted": YESTERDAY}, {}),
    ("days_since_contact", "gt", 7, {"last_contacted": LONG_AGO}, {}),
    (
        "days_since_contact",
        "eq",
        1,
        {"last_contacted": YESTERDAY},
        {"last_contacted": LONG_AGO},
    ),
    ("days_since_contact", "empty", None, {}, {"last_contacted": YESTERDAY}),
    ("custom_fields.plan", "eq", "gold", {"plan": "gold"}, {"plan": "tin"}),
    ("custom_fields.plan", "neq", "gold", {}, {"plan": "gold"}),
    ("custom_fields.plan", "in", ["gold"], {"plan": "gold"}, {}),
    ("custom_fields.plan", "not_in", ["gold"], {}, {"plan": "gold"}),
    ("custom_fields.plan", "empty", None, {}, {"plan": "gold"}),
    ("custom_fields.note", "contains", "VIP", {"note": "a vip"}, {}),
    ("custom_fields.note", "not_contains", "VIP", {}, {"note": "a vip"}),
    ("custom_fields.seats", "gt", 9, {"seats": 10}, {"seats": 9}),
    ("custom_fields.seats", "lt", "9.5", {"seats": 9}, {}),
    ("custom_fields.seats", "eq", 10, {"seats": 10.0}, {"seats": 1}),
    ("custom_fields.trial", "true", None, {"trial": True}, {"trial": False}),
    ("custom_fields.trial", "false", None, {}, {"trial": True}),
    ("custom_fields.ends", "gt", "2026-01-31", {"ends": "2026-02-01"}, {}),
]
CUSTOM = {"plan", "note", "seats", "trial", "ends"}


@pytest.fixture
def custom_fields(org_a):
    with rls_org(org_a):
        for key, kind in (
            ("plan", "dropdown"),
            ("note", "text"),
            ("seats", "number"),
            ("trial", "checkbox"),
            ("ends", "date"),
        ):
            CustomFieldDefinition.objects.create(
                org=org_a,
                target_model="Lead",
                key=key,
                label=key.title(),
                field_type=kind,
                options=[
                    {"value": "gold", "label": "Gold"},
                    {"value": "tin", "label": "Tin"},
                ]
                if kind == "dropdown"
                else None,
            )


def _values(values):
    columns = {k: v for k, v in values.items() if k not in CUSTOM}
    return {**columns, "custom_fields": {k: values[k] for k in CUSTOM & set(values)}}


@pytest.mark.django_db
class TestScores:
    @pytest.mark.parametrize(("field", "op", "value", "yes", "no"), CONDITIONS)
    def test_each_condition(
        self, admin_client, org_a, custom_fields, field, op, value, yes, no
    ):
        made = admin_client.post(
            RULES,
            _body(conditions=[{"field": field, "op": op, "value": value}]),
            format="json",
        )
        assert made.status_code == 201, made.content
        _lead(org_a, **{**_values(yes), "first_name": "Yes"})
        _lead(org_a, **{**_values(no), "first_name": "No"})
        assert _scores(admin_client) == {"Yes": 20, "No": 0}

    def test_days_since_created(self, admin_client, org_a):
        _rule(org_a, [{"field": "days_since_created", "op": "gt", "value": 30}])
        old = _lead(org_a, first_name="Old")
        with rls_org(org_a):
            Lead.objects.filter(pk=old.pk).update(
                created_at=timezone.now() - timedelta(days=40)
            )
        _lead(org_a, first_name="New")
        assert _scores(admin_client) == {"Old": 20, "New": 0}

    def test_tags(self, admin_client, org_a):
        with rls_org(org_a):
            hot = Tags.objects.create(org=org_a, name="hot", slug="hot")
            big = Tags.objects.create(org=org_a, name="big", slug="big")
        _lead(org_a, first_name="None")
        with rls_org(org_a):
            _lead(org_a, first_name="Both").tags.add(hot, big)
        points = {"eq": 1, "neq": 2, "in": 4, "not_in": 8, "empty": 16, "not_empty": 32}
        for op, worth in points.items():
            value = {"eq": str(hot.pk), "neq": str(hot.pk)}.get(op)
            if op in ("in", "not_in"):
                value = [str(hot.pk), str(big.pk)]
            made = admin_client.post(
                RULES,
                _body(
                    points=worth,
                    conditions=[{"field": "tags", "op": op, "value": value}],
                ),
                format="json",
            )
            assert made.status_code == 201, made.content
        assert _scores(admin_client) == {"Both": 1 + 4 + 32, "None": 2 + 8 + 16}

    def test_points_add_up_and_can_be_taken_away(self, admin_client, org_a):
        both = [*REFERRAL, {"field": "city", "op": "eq", "value": "Pune"}]
        _rule(org_a, points=20)
        _rule(org_a, both, points=5, match="all")
        _rule(org_a, both, points=-30, match="any")
        _lead(org_a, first_name="One", source="referral")
        _lead(org_a, first_name="Two", source="referral", city="Pune")
        assert _scores(admin_client) == {"One": -10, "Two": -5}

    def test_no_switched_on_rule_means_no_score(self, admin_client, org_a, org_b):
        _rule(org_a, is_active=False)
        _rule(org_b)
        _lead(org_a, source="referral")
        body = admin_client.get("/api/leads/").json()
        assert body["scoring"] is False
        assert body["open_leads"]["open_leads"][0]["score"] is None

    def test_a_rule_on_a_field_that_is_gone_is_skipped(
        self, admin_client, org_a, custom_fields
    ):
        _rule(org_a)
        gone = _rule(
            org_a, [{"field": "custom_fields.plan", "op": "not_empty", "value": None}]
        )
        _lead(org_a, source="referral", custom_fields={"plan": "gold"})
        assert _scores(admin_client) == {"Maria": 40}
        with rls_org(org_a):
            CustomFieldDefinition.objects.filter(org=org_a).update(is_active=False)
        assert _scores(admin_client) == {"Maria": 20}
        assert admin_client.get(f"{RULES}{gone.id}/").json()["problem"]
        # It can still be switched off.
        off = admin_client.patch(
            f"{RULES}{gone.id}/", {"is_active": False}, format="json"
        )
        assert off.status_code == 200

    def test_a_custom_field_of_another_type_does_not_break_the_list(
        self, admin_client, org_a, custom_fields
    ):
        _rule(org_a, [{"field": "custom_fields.seats", "op": "gt", "value": 5}])
        _lead(org_a, custom_fields={"seats": {"a": "text"}})
        assert admin_client.get("/api/leads/?sort=score").status_code == 200

    def test_the_best_come_first_across_pages(self, admin_client, org_a):
        _rule(org_a)
        for n in range(3):
            _lead(org_a, first_name=f"Good {n}", source="referral")
            _lead(org_a, first_name=f"Plain {n}")
        first = _scores(admin_client, "?sort=score&limit=3")
        rest = _scores(admin_client, "?sort=score&limit=3&offset=3")
        assert list(first) == ["Good 2", "Good 1", "Good 0"]
        assert list(rest) == ["Plain 2", "Plain 1", "Plain 0"]

    def test_a_member_sees_scores_only_of_their_own_leads(
        self, user_client, user_profile, org_a
    ):
        _rule(org_a)
        _lead(org_a, first_name="Hidden", source="referral")
        with rls_org(org_a):
            _lead(org_a, first_name="Mine", source="referral").assigned_to.add(
                user_profile
            )
        assert _scores(user_client, "?sort=score") == {"Mine": 20}

    def test_the_lead_says_which_rules_scored(self, admin_client, org_a):
        _rule(org_a)
        _rule(org_a, [{"field": "city", "op": "not_empty", "value": None}], name="City")
        lead = _lead(org_a, source="referral")
        body = admin_client.get(f"/api/leads/{lead.pk}/").json()
        assert body["lead_obj"]["score"] == 20
        assert body["score_rules"] == [{"name": "Referral", "points": 20}]

    def test_the_board_shows_it(self, admin_client, org_a):
        _rule(org_a)
        _lead(org_a, source="referral")
        columns = admin_client.get("/api/leads/kanban/").json()["columns"]
        assert [c["score"] for col in columns for c in col["leads"]] == [20]

    def test_a_saved_view_keeps_the_order(self, admin_client, org_a):
        made = admin_client.post(
            "/api/saved-views/",
            {"module": "leads", "name": "Best", "filters": {"sort": "score"}},
            format="json",
        )
        assert made.status_code == 201, made.content

    def test_a_rule_costs_no_query_per_lead(self, admin_client, org_a):
        def cost():
            with CaptureQueriesContext(connection) as queries:
                admin_client.get("/api/leads/?sort=score")
            return len(queries)

        added = []
        for leads in (1, 5):
            for _ in range(leads):
                _lead(org_a, source="referral")
            cost()
            without = cost()
            rule = _rule(org_a)
            added.append(cost() - without)
            with rls_org(org_a):
                rule.delete()
        assert added[0] == added[1]
        assert added[0] <= 5


@pytest.mark.postgres_only
def test_rules_are_isolated_by_row_level_security(org_a, org_b):
    from common.testing import clear_rls_context, set_rls_context

    _rule(org_a)
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL only")
    set_rls_context(org_b)
    assert ScoringRule.objects.count() == 0
    set_rls_context(org_a)
    assert ScoringRule.objects.count() == 1
    clear_rls_context()

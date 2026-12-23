"""`GET /api/opportunities/forecast/`: sales expected by month and by person."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from common.testing import set_rls_context
from opportunity.models import Opportunity

URL = "/api/opportunities/forecast/"
TODAY = date(2026, 11, 18)


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setattr("django.utils.timezone.localdate", lambda *a, **k: TODAY)


def _deal(org, amount="1000", stage="PROPOSAL", closed_on=TODAY, to=(), **fields):
    """An open deal in Proposal is 50% likely unless told otherwise."""
    set_rls_context(org)
    deal = Opportunity.objects.create(
        name=fields.pop("name", f"Deal {Opportunity.objects.count()}"),
        org=org,
        stage=stage,
        amount=None if amount is None else Decimal(amount),
        currency=fields.pop("currency", "USD"),
        closed_on=closed_on,
        **fields,
    )
    deal.assigned_to.set(to)
    return deal


def _get(client, **params):
    response = client.get(URL, params)
    assert response.status_code == 200, response.data
    return response.json()


def _month(body, month):
    return next(m["figures"] for m in body["months"] if m["month"] == month)


def _money(figures, currency="USD"):
    row = next(r for r in figures["by_currency"] if r["currency"] == currency)
    return tuple(Decimal(row[f]) for f in ("won", "expected", "best_case"))


@pytest.mark.django_db
class TestMonths:
    def test_three_months_back_to_five_ahead_even_when_empty(self, admin_client):
        body = _get(admin_client)
        assert [m["month"] for m in body["months"]] == [
            "2026-08-01",
            "2026-09-01",
            "2026-10-01",
            "2026-11-01",
            "2026-12-01",
            "2027-01-01",
            "2027-02-01",
            "2027-03-01",
            "2027-04-01",
        ]
        assert body["this_month"] == body["people_month"] == "2026-11-01"
        assert _month(body, "2026-11-01") == {
            "won_deals": 0,
            "open_deals": 0,
            "by_currency": [],
        }
        assert body["people"] == []

    def test_expected_is_won_plus_open_deals_at_their_probability(
        self, admin_client, org_a
    ):
        _deal(org_a, "300", stage="CLOSED_WON")
        _deal(org_a, "1000")
        _deal(org_a, "200", probability=75)
        _deal(org_a, "9000", stage="CLOSED_LOST")

        figures = _month(_get(admin_client), "2026-11-01")

        assert _money(figures) == (300, 950, 1500)
        assert (figures["won_deals"], figures["open_deals"]) == (1, 2)

    def test_a_deal_counts_in_the_month_of_its_close_date(self, admin_client, org_a):
        _deal(org_a, "10", closed_on=date(2026, 11, 30))
        _deal(org_a, "20", closed_on=date(2026, 12, 1))
        _deal(org_a, "40", closed_on=date(2027, 4, 30))
        _deal(org_a, "80", closed_on=date(2027, 5, 1))
        _deal(org_a, "160", stage="CLOSED_WON", closed_on=date(2026, 8, 1))
        _deal(org_a, "320", stage="CLOSED_WON", closed_on=date(2026, 7, 31))

        body = _get(admin_client)

        assert {
            m["month"]: _money(m["figures"])[2]
            for m in body["months"]
            if m["figures"]["by_currency"]
        } == {"2026-08-01": 160, "2026-11-01": 10, "2026-12-01": 20, "2027-04-01": 40}

    def test_an_open_deal_past_its_month_is_overdue_not_expected(
        self, admin_client, org_a
    ):
        _deal(org_a, "100", closed_on=date(2026, 10, 31))
        _deal(org_a, "100", closed_on=date(2020, 1, 1))
        # Late, but this month can still hold it.
        _deal(org_a, "7", closed_on=date(2026, 11, 1))
        _deal(org_a, "50", stage="CLOSED_WON", closed_on=date(2026, 10, 31))

        body = _get(admin_client)

        assert _money(_month(body, "2026-10-01")) == (50, 50, 50)
        assert _money(body["overdue"]) == (0, 100, 200)
        assert body["overdue"]["open_deals"] == 2
        assert _month(body, "2026-11-01")["open_deals"] == 1

    def test_open_deals_without_a_date_are_apart(self, admin_client, org_a):
        _deal(org_a, "100", closed_on=None)
        body = _get(admin_client)
        assert body["no_date"]["open_deals"] == 1
        assert _money(body["no_date"]) == (0, 50, 100)
        assert all(not m["figures"]["open_deals"] for m in body["months"])

    def test_two_currencies_are_never_added(self, admin_client, org_a):
        org_a.default_currency = "INR"
        org_a.save()
        _deal(org_a, "100", currency="EUR")
        _deal(org_a, "10", currency="")
        _deal(org_a, "20", currency="INR")

        figures = _month(_get(admin_client), "2026-11-01")

        assert [r["currency"] for r in figures["by_currency"]] == ["EUR", "INR"]
        assert _money(figures, "EUR") == (0, 50, 100)
        assert _money(figures, "INR") == (0, 15, 30)

    def test_a_deal_with_no_amount_is_counted_and_adds_no_money(
        self, admin_client, org_a
    ):
        _deal(org_a, None, currency="GBP")
        figures = _month(_get(admin_client), "2026-11-01")
        assert figures == {"won_deals": 0, "open_deals": 1, "by_currency": []}


@pytest.mark.django_db
class TestPeople:
    def test_each_person_on_a_deal_is_given_all_of_it(
        self, admin_client, org_a, admin_profile, user_profile
    ):
        _deal(org_a, "1000", to=[admin_profile, user_profile])
        _deal(org_a, "300", stage="CLOSED_WON", to=[user_profile])
        _deal(org_a, "80")

        body = _get(admin_client)

        rows = {
            (p["user"] or {}).get("id"): _money(p["figures"]) for p in body["people"]
        }
        assert rows == {
            str(user_profile.id): (300, 800, 1300),
            str(admin_profile.id): (0, 500, 1000),
            None: (0, 40, 80),
        }
        # Largest expected first, nobody last.
        assert [(p["user"] or {}).get("id") for p in body["people"]] == [
            str(user_profile.id),
            str(admin_profile.id),
            None,
        ]
        # The month counts the shared deal once.
        assert _money(_month(body, "2026-11-01")) == (300, 840, 1380)

    def test_month_picks_whose_figures_are_split(
        self, admin_client, org_a, user_profile
    ):
        _deal(org_a, "100", closed_on=date(2026, 12, 9), to=[user_profile])
        assert _get(admin_client)["people"] == []
        body = _get(admin_client, month="2026-12-20")
        assert body["people_month"] == "2026-12-01"
        assert [p["user"]["name"] for p in body["people"]] == [user_profile.user.name]

    def test_a_past_month_leaves_out_its_overdue_deals(
        self, admin_client, org_a, user_profile
    ):
        _deal(org_a, "100", closed_on=date(2026, 10, 9), to=[user_profile])
        assert _get(admin_client, month="2026-10-01")["people"] == []

    @pytest.mark.parametrize("month", ["soon", "2026-13-01", "2026-12"])
    def test_a_month_that_is_not_a_date_is_refused(self, admin_client, month):
        assert admin_client.get(URL, {"month": month}).status_code == 400

    @pytest.mark.parametrize("month", ["2026-07-31", "2027-05-01", "0001-01-01"])
    def test_a_month_outside_the_forecast_is_refused(self, admin_client, month):
        assert admin_client.get(URL, {"month": month}).status_code == 400


@pytest.mark.django_db
class TestWhoSeesWhat:
    def test_a_member_sees_their_own_deals_and_nobody_by_name(
        self, user_client, org_a, user_profile, admin_profile
    ):
        mine = _deal(org_a, "100", to=[user_profile, admin_profile])
        _deal(org_a, "900", to=[admin_profile])
        Opportunity.objects.filter(pk=mine.pk).update(created_by=user_profile.user)

        body = _get(user_client)

        # Created by and assigned to the same person, with a second assignee:
        # still once.
        assert _money(_month(body, "2026-11-01")) == (0, 50, 100)
        assert body["people"] == []

    def test_another_orgs_deals_never_count(self, admin_client, org_a, org_b):
        _deal(org_b, "100")
        _deal(org_b, "100", closed_on=None)
        _deal(org_b, "100", closed_on=TODAY - timedelta(days=90))
        set_rls_context(org_a)
        body = _get(admin_client)
        assert not any(m["figures"]["open_deals"] for m in body["months"])
        assert body["no_date"]["open_deals"] == body["overdue"]["open_deals"] == 0
        assert body["people"] == []

    def test_signed_out_is_refused(self, unauthenticated_client):
        assert unauthenticated_client.get(URL).status_code in (401, 403)

    def test_off_with_the_pipeline_module(self, admin_client, org_a):
        org_a.modules_off = ["deals"]
        org_a.save()
        assert admin_client.get(URL).status_code in (403, 404)

    def test_the_cost_does_not_grow_with_the_deals(
        self, admin_client, org_a, user_profile, django_assert_max_num_queries
    ):
        for n in range(6):
            _deal(org_a, "10", closed_on=TODAY + timedelta(days=n), to=[user_profile])
        with django_assert_max_num_queries(12):
            _get(admin_client)

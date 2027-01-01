"""What a deal is worth, how likely it is and who closed it."""

from decimal import Decimal

import pytest

from invoices.models import Product
from leads.models import Lead
from opportunity.models import Opportunity, OpportunityLineItem

pytestmark = pytest.mark.django_db


def _patch(client, deal, **body):
    response = client.patch(f"/api/opportunities/{deal.pk}/", body, format="json")
    assert response.status_code == 200, response.content
    deal.refresh_from_db()
    return deal


@pytest.fixture
def deal(org_a, user_profile):
    deal = Opportunity.objects.create(
        name="D", stage="PROSPECTING", amount=1000, org=org_a
    )
    deal.assigned_to.add(user_profile)
    return deal


def test_a_converted_lead_keeps_its_currency_and_a_long_name(admin_client, org_a):
    org_a.default_currency = "USD"
    org_a.save()
    lead = Lead.objects.create(
        first_name="A" * 40,
        last_name="B",
        email="c@example.com",
        company_name="C" * 230,
        opportunity_amount=5000,
        currency="EUR",
        status="assigned",
        org=org_a,
    )
    url = f"/api/leads/{lead.pk}/"
    response = admin_client.patch(url, {"status": "converted"}, format="json")
    assert response.status_code == 200
    made = Opportunity.objects.get()
    assert (made.amount, made.currency) == (5000, "EUR")
    assert len(made.name) == 255


def test_a_move_takes_the_new_stages_odds_unless_given_others(admin_client, deal):
    assert _patch(admin_client, deal, stage="NEGOTIATION").probability == 75
    assert (
        _patch(admin_client, deal, stage="PROPOSAL", probability=33).probability == 33
    )
    assert _patch(admin_client, deal, description="x").probability == 33
    lost = _patch(admin_client, deal, stage="CLOSED_LOST", closed_on="2027-01-01")
    assert lost.probability == 0


def test_a_win_stays_with_whoever_won_it(
    admin_client, user_client, deal, user_profile, admin_profile
):
    won = {"stage": "CLOSED_WON", "closed_on": "2027-01-01"}
    assert _patch(user_client, deal, **won).closed_by == user_profile
    again = _patch(admin_client, deal, description="typo", **won)
    assert again.closed_by == user_profile
    assert _patch(admin_client, deal, stage="NEGOTIATION").closed_by is None
    assert _patch(admin_client, deal, **won).closed_by == admin_profile


def test_a_free_item_is_free(admin_client, deal, org_a):
    product = Product.objects.create(name="P", price=250, org=org_a)
    url = f"/api/opportunities/{deal.pk}/line-items/"
    line = {"product_id": str(product.pk), "name": "P", "quantity": "1"}
    for body, total in (({**line, "unit_price": "0"}, 0), (line, 250)):
        assert admin_client.post(url, body, format="json").status_code == 201
        deal.refresh_from_db()
        assert deal.amount == total


def test_lines_round_as_the_invoice_does(deal, org_a):
    for quantity, price, discount in (("1.50", "1.01", 10), ("0.50", "0.05", 0)):
        OpportunityLineItem.objects.create(
            opportunity=deal,
            name="a",
            quantity=Decimal(quantity),
            unit_price=Decimal(price),
            discount_type="PERCENTAGE",
            discount_value=discount,
            org=org_a,
        )
    deal.refresh_from_db()
    # 1.515 is 1.52 less 0.15, and 0.025 is 0.03.
    assert deal.amount == Decimal("1.40")

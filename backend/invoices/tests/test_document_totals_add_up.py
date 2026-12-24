"""The figures printed on a document add up to its total.

The discount and the tax were summed unrounded and each column then rounded on
its own, so an invoice could print 149.50 - 7.48 + 28.40 and ask for 170.43.
The web and mobile forms round each step, so they had previewed 170.42.
"""

from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.models import Account
from contacts.models import Contact
from invoices.models import Estimate, Invoice, RecurringInvoice, document_totals


@pytest.fixture
def body(org_a, admin_user):
    account = Account.objects.create(name="Buyer Co", org=org_a, created_by=admin_user)
    contact = Contact.objects.create(
        first_name="Ada", last_name="Buyer", org=org_a, created_by=admin_user
    )
    return {
        "account_id": str(account.id),
        "contact_id": str(contact.id),
        "currency": "USD",
        "discount_type": "PERCENTAGE",
        "discount_value": "5",
        "tax_rate": "20",
        "line_items": [{"name": "Seat", "quantity": "1", "unit_price": "149.50"}],
    }


@pytest.mark.django_db
class TestDocumentTotalsAddUp:
    def test_invoice(self, admin_client, body):
        response = admin_client.post(
            "/api/invoices/",
            {
                **body,
                "invoice_title": "Seats",
                "issue_date": str(timezone.localdate()),
                "shipping_amount": "10",
            },
            format="json",
        )

        assert response.status_code == 201, response.content
        invoice = Invoice.objects.get()
        assert invoice.discount_amount == Decimal("7.48")
        assert invoice.tax_amount == Decimal("28.40")
        assert invoice.total_amount == invoice.amount_due == Decimal("180.42")

    def test_estimate(self, admin_client, body):
        response = admin_client.post(
            "/api/invoices/estimates/",
            {**body, "title": "Seats", "issue_date": str(timezone.localdate())},
            format="json",
        )

        assert response.status_code == 201, response.content
        estimate = Estimate.objects.get()
        assert estimate.discount_amount == Decimal("7.48")
        assert estimate.tax_amount == Decimal("28.40")
        assert estimate.total_amount == Decimal("170.42")

    def test_recurring_schedule(self, admin_client, body):
        response = admin_client.post(
            "/api/invoices/recurring/",
            {
                **body,
                "title": "Seats",
                "frequency": "MONTHLY",
                "start_date": str(timezone.localdate()),
                "next_generation_date": str(timezone.localdate()),
            },
            format="json",
        )

        assert response.status_code == 201, response.content
        assert RecurringInvoice.objects.get().total_amount == Decimal("170.42")


def test_a_flat_discount_is_capped_at_the_subtotal():
    assert document_totals(Decimal("40"), "FIXED", Decimal("50"), Decimal("20")) == (
        Decimal("40"),
        Decimal("0"),
        Decimal("0"),
    )

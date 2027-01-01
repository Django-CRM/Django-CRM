"""Invoicing an estimate the client turned down does not record it as accepted."""

import pytest

from invoices.models import Estimate

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "before, after, accepted",
    [
        ("Declined", "Declined", False),
        ("Expired", "Expired", False),
        ("Sent", "Accepted", True),
    ],
)
def test_what_converting_leaves_on_it(admin_client, org_a, before, after, accepted):
    estimate = Estimate.objects.create(
        title="Roof", client_name="Pat", client_email="pat@example.com", org=org_a
    )
    Estimate.objects.filter(pk=estimate.pk).update(status=before)
    response = admin_client.post(f"/api/invoices/estimates/{estimate.pk}/convert/")
    assert response.status_code in (200, 201), response.content
    estimate.refresh_from_db()
    assert estimate.status == after
    assert bool(estimate.accepted_at) is accepted
    assert estimate.converted_to_invoice_id

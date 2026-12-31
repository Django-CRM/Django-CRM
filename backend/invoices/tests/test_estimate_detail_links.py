"""What an estimate's detail says beyond the estimate itself."""

import pytest
from rest_framework.test import APIClient

from accounts.models import Account
from common.models import PersonalAccessToken
from invoices.models import Estimate, Invoice


@pytest.fixture
def estimate(org_a, user_profile):
    account = Account.objects.create(name="Acme", org=org_a)
    invoice = Invoice.objects.create(
        org=org_a, account=account, invoice_title="Work", client_name="Acme"
    )
    estimate = Estimate.objects.create(
        org=org_a,
        account=account,
        title="Work",
        client_name="Acme",
        status="Sent",
        converted_to_invoice=invoice,
    )
    estimate.assigned_to.add(user_profile)
    return estimate


def _detail(client, estimate):
    response = client.get(f"/api/invoices/estimates/{estimate.id}/")
    assert response.status_code == 200, response.content
    return response.json()["estimate"]


def _token_client(profile, *scopes):
    raw, _ = PersonalAccessToken.generate(
        profile=profile, name="t", scopes=list(scopes)
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


@pytest.mark.django_db
def test_the_converted_invoice_is_only_named(user_client, estimate):
    invoice = estimate.converted_to_invoice
    assert user_client.get(f"/api/invoices/{invoice.id}/").status_code == 404
    assert _detail(user_client, estimate)["converted_to_invoice"] == {
        "id": str(invoice.id),
        "invoice_number": invoice.invoice_number,
    }


@pytest.mark.django_db
def test_a_credential_that_only_reads_does_not_get_the_client_link(
    admin_client, admin_profile, org_a, estimate
):
    """The link accepts or declines the estimate without signing in."""
    org_key = APIClient()
    org_key.credentials(HTTP_TOKEN=org_a.api_key)
    for client in (
        org_key,
        _token_client(admin_profile, "invoices:read"),
        _token_client(admin_profile, "*:read"),
    ):
        response = client.get(f"/api/invoices/estimates/{estimate.id}/")
        assert response.status_code == 200, response.content
        assert estimate.public_token not in response.content.decode()
        assert response.json()["estimate"]["public_url"] is None

    for client in (
        admin_client,
        _token_client(admin_profile),
        _token_client(admin_profile, "invoices:read", "invoices:write"),
    ):
        body = _detail(client, estimate)
        assert body["public_url"] == estimate.public_url
        assert "public_token" not in body

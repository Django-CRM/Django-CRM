"""A client signs an estimate when accepting it: drawn or by typed name. What
they signed then stays as it was, and is shown on the page, the PDF and the
estimates list."""

import base64
import datetime
from decimal import Decimal
from unittest import mock

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account
from contacts.models import Contact
from invoices import pdf
from invoices.models import Estimate, EstimateLineItem

STROKES = [[20, 100, 120, 40, 260, 130], [300, 60, 420, 150]]
DRAWN = {"kind": "drawn", "strokes": STROKES}


@pytest.fixture
def estimate(org_a, admin_user):
    account = Account.objects.create(name="Northwind", org=org_a)
    contact = Contact.objects.create(first_name="Dana", last_name="Buyer", org=org_a)
    row = Estimate.objects.create(
        title="Fit-out",
        account=account,
        contact=contact,
        client_name="Dana Buyer",
        currency="USD",
        status="Sent",
        terms="Half up front",
        issue_date=timezone.localdate(),
        org=org_a,
        created_by=admin_user,
    )
    EstimateLineItem.objects.create(
        estimate=row, org=org_a, description="Work", unit_price=Decimal("1000")
    )
    return row


def _accept(estimate, **body):
    return APIClient().post(
        f"/api/public/estimate/{estimate.public_token}/accept/",
        {"name": "Dana <b>Buyer</b>", "email": "dana@buyer.example", **body},
        format="json",
    )


def _public(estimate):
    return APIClient().get(f"/api/public/estimate/{estimate.public_token}/").json()


def _html(estimate):
    with (
        mock.patch.object(pdf, "check_weasyprint"),
        mock.patch.object(pdf, "_render_apart", return_value=b"%PDF-") as write,
    ):
        pdf.generate_estimate_pdf(estimate)
    return write.call_args.args[0]


def test_a_drawn_signature_is_kept_and_shown(estimate, admin_client):
    assert _public(estimate)["acceptance"] is None
    assert _accept(estimate, signature=DRAWN).status_code == 200
    estimate.refresh_from_db()

    assert (estimate.signature_kind, estimate.signature_strokes) == ("drawn", STROKES)
    shown = _public(estimate)["acceptance"]
    assert shown["signature_kind"] == "drawn"
    assert shown["signature_strokes"] == STROKES
    assert "dana@buyer.example" not in str(shown)

    html = _html(estimate)
    svg = base64.b64decode(
        html.split("data:image/svg+xml;base64,")[1].split('"')[0]
    ).decode()
    assert "M20 100L120 40L260 130" in svg and "M300 60L420 150" in svg
    assert "Dana &lt;b&gt;Buyer&lt;/b&gt;" in html
    assert "sign below" not in html

    row = admin_client.get("/api/invoices/estimates/").json()["results"][0]
    assert row["accepted_by_name"] == "Dana <b>Buyer</b>"
    assert row["signature_kind"] == "drawn"
    assert "signature_strokes" not in row


def test_a_typed_name_is_a_signature(estimate):
    # Strokes sent beside a typed signature are not kept.
    body = {"kind": "typed", "strokes": STROKES}
    assert _accept(estimate, signature=body).status_code == 200
    estimate.refresh_from_db()
    assert (estimate.signature_kind, estimate.signature_strokes) == ("typed", [])
    html = _html(estimate)
    assert 'class="signature-typed"' in html and "image/svg" not in html


def test_accepting_without_one_still_works_and_is_not_called_signed(estimate):
    assert _accept(estimate).status_code == 200
    estimate.refresh_from_db()
    assert estimate.signature_kind == ""
    html = _html(estimate)
    assert "Accepted by" in html and "Signed by" not in html


@pytest.mark.parametrize(
    "signature",
    [
        "scribble",
        {"kind": "stamp"},
        {"kind": "drawn"},
        {"kind": "drawn", "strokes": []},
        {"kind": "drawn", "strokes": [[10, 10, 12, 11]]},  # an accidental dot
        {"kind": "drawn", "strokes": [[10, 10, 200]]},
        {"kind": "drawn", "strokes": [[10, 10, 601, 50]]},
        {"kind": "drawn", "strokes": [[10, 10, 200, 241]]},
        {"kind": "drawn", "strokes": [[10, 10, 200, '"/><script>']]},
        {"kind": "drawn", "strokes": [[0, 0, 600, 200] * 2000]},
    ],
)
def test_a_signature_that_is_not_one_accepts_nothing(estimate, signature):
    res = _accept(estimate, signature=signature)
    assert res.status_code == 400
    assert "signature" in res.json()["message"].lower()
    estimate.refresh_from_db()
    assert (estimate.status, estimate.signature_kind) == ("Sent", "")


def test_what_the_client_accepted_can_no_longer_be_edited(estimate, admin_client):
    url = f"/api/invoices/estimates/{estimate.pk}/"
    # Before the client accepts, the wording of a sent estimate is open.
    assert admin_client.put(url, {"terms": "Net 30"}, format="json").status_code == 200
    assert _accept(estimate, signature=DRAWN).status_code == 200

    other = Contact.objects.create(first_name="Sam", org=estimate.org)
    later = str(timezone.localdate() + datetime.timedelta(days=9))
    for change in (
        {"terms": "All up front"},
        {"title": "Other work"},
        {"notes": "New"},
        {"introduction": "Hi"},
        {"client_name": "Somebody else"},
        {"contact_id": str(other.pk)},
        {"expiry_date": later},
    ):
        res = admin_client.put(url, change, format="json")
        assert res.status_code == 400, change
        assert set(res.json()["errors"]) == set(change)

    # Sending back what is stored is no change, and the link is still theirs.
    body = {"terms": "Net 30", "public_link_enabled": False}
    assert admin_client.put(url, body, format="json").status_code == 200
    estimate.refresh_from_db()
    assert (estimate.terms, estimate.public_link_enabled) == ("Net 30", False)


def test_staff_cannot_write_a_signature(estimate, admin_client):
    body = {"signature_kind": "typed", "accepted_by_name": "Dana"}
    admin_client.put(f"/api/invoices/estimates/{estimate.pk}/", body, format="json")
    estimate.refresh_from_db()
    assert (estimate.signature_kind, estimate.accepted_by_name) == ("", "")


def test_raising_the_invoice_keeps_the_day_the_client_accepted(estimate, admin_client):
    assert _accept(estimate, signature=DRAWN).status_code == 200
    day = timezone.now() - datetime.timedelta(days=5)
    Estimate.objects.filter(pk=estimate.pk).update(accepted_at=day)
    res = admin_client.post(f"/api/invoices/estimates/{estimate.pk}/convert/")
    assert res.status_code == 201
    estimate.refresh_from_db()
    assert estimate.accepted_at == day
    assert estimate.signature_strokes == STROKES


def test_the_signed_pdf_renders(estimate):
    pytest.importorskip("weasyprint")
    assert _accept(estimate, signature=DRAWN).status_code == 200
    estimate.refresh_from_db()
    assert pdf.generate_estimate_pdf(estimate).startswith(b"%PDF-")


def test_the_pdf_stylesheet_styles_the_estimate(estimate):
    """`invoice.css` names none of the estimate's classes, so with it every
    estimate went out unstyled."""
    with (
        mock.patch.object(pdf, "check_weasyprint"),
        mock.patch.object(pdf, "_render_apart", return_value=b"%PDF-") as write,
    ):
        pdf.generate_estimate_pdf(estimate)
    html, css = write.call_args.args
    for name in ("addresses", "invoice-details", "line-items", "totals-table"):
        assert f'class="{name}"' in html
        assert f".{name}" in css

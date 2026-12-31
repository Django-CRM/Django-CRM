"""An organization's own invoice HTML is rendered in a process with limits."""

import threading
import time
from datetime import date
from unittest.mock import patch

import pytest
from django.core.cache import cache

from accounts.models import Account
from invoices import pdf
from invoices.models import Invoice, InvoiceTemplate


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache.clear()
    yield
    cache.clear()


def _invoice(org, html="", css=""):
    template = InvoiceTemplate.objects.create(
        name="T", template_html=html, template_css=css, org=org
    )
    return Invoice.objects.create(
        invoice_title="March",
        client_name="Acme",
        due_date=date(2026, 12, 31),
        account=Account.objects.create(name="Acme", org=org),
        org=org,
        template=template,
    )


HEAVY = "<div style='display:flex'>" * 12 + "x"
HUNGRY = "<pre style='tab-size:60000000'>a&#9;b</pre>"


@pytest.mark.django_db
class TestLimits:
    def test_an_ordinary_custom_template_renders(self, org_a):
        out = pdf.generate_invoice_pdf(_invoice(org_a, "<h1>{{ client_name }}</h1>"))
        assert out.startswith(b"%PDF-")

    def test_one_that_takes_too_long_is_stopped(self, org_a):
        invoice = _invoice(org_a, HEAVY)
        with patch.object(pdf, "CUSTOM_RENDER_SECONDS", 2):
            started = time.monotonic()
            with pytest.raises(pdf.PdfRefused, match="too long"):
                pdf.generate_invoice_pdf(invoice)
            assert time.monotonic() - started < 8

    def test_a_stopped_template_is_not_tried_again_until_it_is_edited(self, org_a):
        invoice = _invoice(org_a, HEAVY)
        with patch.object(pdf, "CUSTOM_RENDER_SECONDS", 2):
            with pytest.raises(pdf.PdfRefused):
                pdf.generate_invoice_pdf(invoice)
        with patch.object(pdf.subprocess, "run") as run:
            with pytest.raises(pdf.PdfRefused, match="too long"):
                pdf.generate_invoice_pdf(invoice)
        run.assert_not_called()

        invoice.template.template_html = "<p>Lighter</p>"
        assert pdf.generate_invoice_pdf(invoice).startswith(b"%PDF-")

    def test_one_that_needs_too_much_memory_is_stopped(self, org_a):
        with pytest.raises(pdf.PdfRefused):
            pdf.generate_invoice_pdf(_invoice(org_a, HUNGRY))

    def test_custom_css_alone_has_the_limits_too(self, org_a):
        with patch.object(pdf, "_render_apart", return_value=b"%PDF-") as apart:
            pdf.generate_invoice_pdf(_invoice(org_a, css="p { color: red }"))
        apart.assert_called_once()

    def test_the_built_in_template_does_not_need_them(self, org_a):
        with patch.object(pdf, "_render_apart") as apart:
            out = pdf.generate_invoice_pdf(_invoice(org_a))
        apart.assert_not_called()
        assert out.startswith(b"%PDF-")

    def test_one_at_a_time_in_each_worker(self, org_a):
        invoice = _invoice(org_a, "<p>Hi</p>")
        started, finish = threading.Event(), threading.Event()

        def hold():
            with pdf._custom_render:
                started.set()
                finish.wait(10)

        thread = threading.Thread(target=hold)
        thread.start()
        started.wait(10)
        try:
            with pytest.raises(pdf.PdfRefused, match="few seconds"):
                pdf.generate_invoice_pdf(invoice)
        finally:
            finish.set()
            thread.join()
        assert pdf.generate_invoice_pdf(invoice).startswith(b"%PDF-")


@pytest.mark.django_db
def test_the_views_say_why(org_a, admin_client, client):
    invoice = _invoice(org_a, "<p>Hi</p>")
    refused = pdf.PdfRefused("Try again in a few seconds.")
    for caller, url, where in (
        (
            admin_client,
            f"/api/invoices/{invoice.id}/pdf/",
            "invoices.api_views.invoices",
        ),
        (
            client,
            f"/api/public/invoice/{invoice.public_token}/pdf/",
            "invoices.public_views",
        ),
    ):
        with patch(f"{where}.generate_invoice_pdf", side_effect=refused):
            response = caller.get(url)
        assert response.status_code == 503
        assert response.json()["message"] == "Try again in a few seconds."


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["template_html", "template_css"])
def test_a_template_has_a_size_limit(admin_client, field):
    def create(size):
        return admin_client.post(
            "/api/invoices/templates/", {"name": "T", field: "x" * size}, format="json"
        ).status_code

    assert create(200_001) == 400
    assert create(200_000) == 201

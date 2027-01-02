"""Limits on what one organization, or one stranger, can make the server do."""

import contextlib
import io
import socket
import threading
import time
from types import SimpleNamespace
from unittest import mock

import pytest
import urllib3
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from accounts.models import Account
from common.throttles import OrgSentEmailThrottle, PublicPdfThrottle, SentEmailThrottle
from common.utils import LOGO_MAX_SIDE
from contacts.models import Contact
from invoices import pdf
from invoices.models import Estimate, Invoice
from webhooks import ssrf, tasks

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache.clear()
    yield
    cache.clear()


class TestImports:
    @pytest.mark.parametrize(
        "path, header, row",
        [
            ("leads", b"first_name,last_name", b"a,b"),
            ("leads", b"first_name,last_name" + b",email" * 20_000, b"a,b"),
            ("contacts", b"first_name,last_name", b"a,b"),
            ("cases", b"name,status,priority", b"a"),
        ],
    )
    def test_a_file_of_empty_columns_is_refused_at_once(
        self, path, header, row, admin_client
    ):
        data = header + b"," * 40_000 + b"\n" + (row + b"\n") * 400
        started = time.perf_counter()
        response = admin_client.post(
            f"/api/{path}/import/preview/",
            {"file": SimpleUploadedFile("a.csv", data, "text/csv")},
            format="multipart",
        )
        assert time.perf_counter() - started < 2
        assert "Too many columns" in response.content.decode()

    def test_a_very_long_heading_in_an_ad_report(self, admin_client):
        data = b"x" + b" " * 120_000 + b"x\n"
        started = time.perf_counter()
        response = admin_client.post(
            "/api/leads/ad-spend/",
            {"file": SimpleUploadedFile("a.csv", data, "text/csv")},
            format="multipart",
        )
        assert time.perf_counter() - started < 2
        assert response.status_code == 400


def _slow_receiver(lines, gap):
    """A local server that answers 200 one header line at a time."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)

    def run():
        client, _ = server.accept()
        try:
            asked = b""
            while not asked.endswith(b"{}"):
                asked += client.recv(65536)
            client.sendall(b"HTTP/1.1 200 OK\r\n")
            for _ in range(lines):
                time.sleep(gap)
                client.sendall(b"X-A: b\r\n")
            client.sendall(b"Content-Length: 0\r\n\r\n")
        except OSError:
            pass
        finally:
            client.close()
            server.close()

    threading.Thread(target=run, daemon=True).start()
    return server.getsockname()[1]


class TestWebhooks:
    def _post(self, port, timeout):
        parts = ("http", "127.0.0.1", port, "/")
        with (
            mock.patch.object(ssrf, "parse", return_value=parts),
            mock.patch.object(ssrf, "resolve", return_value=["127.0.0.1"]),
        ):
            return ssrf.post("http://x/", b"{}", {}, timeout)

    def test_a_dripping_answer_is_cut_off(self):
        started = time.perf_counter()
        with pytest.raises(urllib3.exceptions.TimeoutError) as caught:
            self._post(_slow_receiver(lines=20, gap=0.3), timeout=1)
        assert time.perf_counter() - started < 3
        assert "Timed out" in tasks.describe_failure(caught.value)

    def test_a_dripping_body_is_cut_off_too(self):
        """A GET keeps what it reads, so its body must finish in time as well."""
        server = socket.create_server(("127.0.0.1", 0))

        def run():
            client, _ = server.accept()
            with contextlib.suppress(OSError), client, server:
                client.recv(65536)
                client.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                for _ in range(20):
                    time.sleep(0.3)
                    client.sendall(b"x")

        threading.Thread(target=run, daemon=True).start()
        parts = ("http", "127.0.0.1", server.getsockname()[1], "/")
        started = time.perf_counter()
        with (
            mock.patch.object(ssrf, "parse", return_value=parts),
            mock.patch.object(ssrf, "resolve", return_value=["127.0.0.1"]),
            pytest.raises(urllib3.exceptions.TimeoutError),
        ):
            ssrf.get("http://x/", {}, timeout=1, max_bytes=1000)
        assert time.perf_counter() - started < 3

    def test_an_ordinary_answer_is_not(self):
        assert self._post(_slow_receiver(lines=2, gap=0.01), timeout=2) == 200

    def test_one_org_holds_only_so_many_workers(self, org_a, org_b):
        sent = []

        def attempt(delivery_id, org_id):
            sent.append(delivery_id)
            if delivery_id < 10:
                tasks.deliver_webhook(delivery_id + 1, org_id)
            if delivery_id == 3:
                tasks.deliver_webhook(100, str(org_b.pk))

        with mock.patch.object(tasks, "attempt_delivery", attempt):
            tasks.deliver_webhook(1, str(org_a.pk))
            assert sent == [1, 2, 3, 100]
            tasks.deliver_webhook(10, str(org_a.pk))
        assert sent[-1] == 10


@pytest.fixture
def documents(org_a, admin_user):
    account = Account.objects.create(org=org_a, name="Buyer")
    contact = Contact.objects.create(
        org=org_a, first_name="D", last_name="B", email="d@b.example", account=account
    )
    shared = {"org": org_a, "account": account, "contact": contact, "status": "Sent"}
    return SimpleNamespace(
        account=account,
        contact=contact,
        invoice=Invoice.objects.create(invoice_title="x", **shared),
        estimate=Estimate.objects.create(title="x", **shared),
    )


def _rate(throttle, rate):
    return mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, {throttle.scope: rate})


class TestPdfs:
    def test_every_kind_is_made_under_the_limits(self, documents, org_a):
        statement = {"currencies": [], "start_date": "x", "end_date": "y"}
        with mock.patch.object(pdf, "_render_apart", return_value=b"%PDF-") as apart:
            pdf.generate_invoice_pdf(documents.invoice)
            pdf.generate_estimate_pdf(documents.estimate)
            pdf.generate_statement_pdf(documents.account, statement)
        assert apart.call_count == 3

    def test_a_built_in_document_still_renders(self, documents):
        assert pdf.generate_invoice_pdf(documents.invoice).startswith(b"%PDF-")
        assert pdf.generate_estimate_pdf(documents.estimate).startswith(b"%PDF-")

    def test_a_template_cannot_multiply_a_long_note(self, documents):
        documents.invoice.notes = "n" * 10_000
        context = {"invoice": documents.invoice, "org": documents.invoice.org}
        with pytest.raises(pdf.PdfRefused):
            pdf.render_invoice_template("{{invoice.notes}}" * 11_000, context)
        filled = pdf.render_invoice_template("<p>{{invoice.notes}}{{no}}</p>", context)
        assert filled == f"<p>{'n' * 10_000}{{{{no}}}}</p>"

    @pytest.mark.parametrize("kind", ["invoice", "estimate"])
    def test_a_shared_link_makes_only_so_many(self, kind, documents):
        url = f"/api/public/{kind}/{getattr(documents, kind).public_token}/pdf/"
        with (
            mock.patch.object(pdf, "_render_apart", return_value=b"%PDF-"),
            _rate(PublicPdfThrottle, "2/hour"),
        ):
            codes = [APIClient().get(url).status_code for _ in range(3)]
        assert codes == [200, 200, 429]

    @pytest.mark.parametrize("side, status", [(LOGO_MAX_SIDE + 1, 400), (300, 200)])
    def test_a_logo_has_a_pixel_limit(
        self, side, status, admin_client, settings, tmp_path
    ):
        settings.MEDIA_ROOT = str(tmp_path)
        file = io.BytesIO()
        Image.new("1", (side, 10)).save(file, "PNG")
        logo = SimpleUploadedFile("l.png", file.getvalue(), "image/png")
        answer = admin_client.patch(
            "/api/org/settings/", {"logo": logo}, format="multipart"
        )
        assert answer.status_code == status


class TestEmailSentByHand:
    def _send(self, client, documents):
        with (
            mock.patch("accounts.views.send_email.delay"),
            mock.patch("invoices.tasks.send_invoice_to_client.delay"),
            mock.patch("invoices.tasks.send_estimate_to_client.delay"),
        ):
            return [
                client.post(
                    f"/api/accounts/{documents.account.pk}/create_mail/",
                    {
                        "message_subject": "Hi",
                        "message_body": "Hi",
                        "recipients": [str(documents.contact.pk)],
                    },
                    format="json",
                ).status_code,
                client.post(f"/api/invoices/{documents.invoice.pk}/send/").status_code,
                client.post(
                    f"/api/invoices/estimates/{documents.estimate.pk}/send/"
                ).status_code,
            ]

    def test_it_works(self, admin_client, documents):
        assert self._send(admin_client, documents) == [200, 200, 200]

    @pytest.mark.parametrize("throttle", [SentEmailThrottle, OrgSentEmailThrottle])
    def test_all_three_share_one_limit(self, throttle, admin_client, documents):
        with _rate(throttle, "2/day"):
            assert self._send(admin_client, documents) == [200, 200, 429]

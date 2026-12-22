"""The automatic reply an address sends when an email opens a ticket.

Its wording is fixed. A From address can be forged, so an acknowledgment that
quoted the email would send a stranger's text to anyone they named.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from django.core import mail
from django.test import override_settings

from cases.inbound.limits import ACKNOWLEDGMENTS_PER_SENDER
from cases.inbound.parser import parse_raw_email
from cases.inbound.pipeline import ingest
from cases.inbound.threading import short_case_id
from cases.models import Case, EmailMessage, InboundMailbox
from cases.tasks import send_ticket_acknowledgment
from conftest import rls_org
from contacts.models import Contact

URL = "/api/cases/mailboxes/"
TOPIC = "arn:aws:sns:us-east-1:123456789012:inbound"


def _mailbox(org, address="support@acme.com", **overrides):
    fields = {
        "provider": "ses",
        "topic_arn": TOPIC,
        "is_active": True,
        "send_acknowledgment": True,
    }
    fields.update(overrides)
    with rls_org(org):
        return InboundMailbox.objects.create(org=org, address=address, **fields)


def _email(n=1, *, from_="Pat Smith <pat@example.com>", subject="Help", headers=()):
    lines = [
        f"From: {from_}",
        "To: support@acme.com",
        f"Subject: {subject}",
        "Date: Sat, 9 May 2026 12:00:00 +0000",
        f"Message-ID: <m{n}@example.com>",
        *headers,
        "MIME-Version: 1.0",
        'Content-Type: text/plain; charset="utf-8"',
    ]
    return parse_raw_email("\r\n".join(lines) + "\r\n\r\nBuy things at evil.example")


@pytest.fixture
def receive(django_capture_on_commit_callbacks, monkeypatch):
    monkeypatch.setattr(send_ticket_acknowledgment, "delay", send_ticket_acknowledgment)

    def run(parsed, mailbox):
        with django_capture_on_commit_callbacks(execute=True):
            return ingest(parsed, mailbox)

    mail.outbox.clear()
    return run


@pytest.mark.django_db
class TestSends:
    def test_a_new_ticket_is_acknowledged_with_its_number(self, org_a, receive):
        result = receive(_email(), _mailbox(org_a))
        assert [m.to for m in mail.outbox] == [["pat@example.com"]]
        sent = mail.outbox[0]
        number = short_case_id(result.case)
        assert sent.subject == f"We received your request [Case #{number}]"
        assert number in sent.body
        assert org_a.name in sent.body
        assert f"/portal/cases/{result.case.id}?org={org_a.id}" in sent.body

    def test_it_is_marked_automatic_and_threads_on_the_email(self, org_a, receive):
        receive(_email(), _mailbox(org_a))
        headers = mail.outbox[0].message()
        assert headers["Auto-Submitted"] == "auto-replied"
        assert headers["X-Auto-Response-Suppress"] == "All"
        assert headers["In-Reply-To"] == "<m1@example.com>"
        assert "<m1@example.com>" in headers["References"]

    @pytest.mark.parametrize("provider", ["ses", "postmark", "mailgun"])
    def test_an_answer_goes_to_the_address_that_took_the_email(
        self, org_a, receive, provider
    ):
        _mailbox(org_a, "other@acme.com")
        receive(_email(), _mailbox(org_a, provider=provider))
        assert mail.outbox[0].reply_to == ["support@acme.com"]

    def test_an_answer_lands_on_the_ticket_and_is_not_acknowledged(
        self, org_a, receive
    ):
        mailbox = _mailbox(org_a)
        case = receive(_email(), mailbox).case
        row = EmailMessage.objects.get(direction="outbound")
        assert (row.case, row.mailbox) == (case, mailbox)
        answer = _email(2, headers=[f"In-Reply-To: <{row.message_id}>"])
        assert receive(answer, mailbox).case == case
        assert len(mail.outbox) == 1

    def test_nothing_the_sender_wrote_is_in_it(self, org_a, receive):
        receive(
            _email(from_="Win Prizes <pat@example.com>", subject="Click bait"),
            _mailbox(org_a),
        )
        text = mail.outbox[0].subject + mail.outbox[0].body
        for theirs in ("Click bait", "Win", "Prizes", "evil.example"):
            assert theirs not in text

    def test_it_is_not_a_first_response(self, org_a, receive):
        case = receive(_email(), _mailbox(org_a)).case
        case.refresh_from_db()
        assert case.first_response_at is None


@pytest.mark.django_db
class TestSendsNothing:
    def test_when_the_address_has_it_off(self, org_a, receive):
        receive(_email(), _mailbox(org_a, send_acknowledgment=False))
        assert Case.objects.filter(org=org_a).count() == 1
        assert mail.outbox == []

    def test_off_is_the_default(self, org_a):
        with rls_org(org_a):
            made = InboundMailbox.objects.create(org=org_a, address="a@acme.com")
        assert made.send_acknowledgment is False

    def test_twice_for_a_repeated_delivery(self, org_a, receive):
        mailbox = _mailbox(org_a)
        receive(_email(), mailbox)
        receive(_email(), mailbox)
        assert len(mail.outbox) == 1

    def test_twice_when_the_task_runs_again(self, org_a, receive):
        case = receive(_email(), _mailbox(org_a)).case
        row = EmailMessage.objects.get(direction="inbound")
        assert send_ticket_acknowledgment(str(row.id), str(org_a.id)) == 0
        assert len(mail.outbox) == 1
        assert case.email_messages.filter(direction="outbound").count() == 1

    @pytest.mark.parametrize(
        "header",
        [
            "Auto-Submitted: auto-generated",
            "Precedence: bulk",
        ],
    )
    def test_for_a_dropped_email(self, org_a, receive, header):
        assert receive(_email(headers=[header]), _mailbox(org_a)).dropped
        assert mail.outbox == []

    @pytest.mark.parametrize(
        "header",
        [
            "List-Id: <news.example.com>",
            "List-Unsubscribe: <https://example.com/u>",
            "X-Auto-Response-Suppress: All",
            "x-auto-response-suppress: OOF, AutoReply",
        ],
    )
    def test_for_mail_a_program_sent(self, org_a, receive, header):
        result = receive(_email(headers=[header]), _mailbox(org_a))
        assert result.created_case
        assert mail.outbox == []

    def test_a_header_that_only_stops_receipts_does_not_stop_it(self, org_a, receive):
        receive(_email(headers=["X-Auto-Response-Suppress: DR, RN"]), _mailbox(org_a))
        assert len(mail.outbox) == 1

    @pytest.mark.parametrize(
        "sender",
        [
            "noreply@shop.example",
            "No-Reply@shop.example",
            "no_reply+7@shop.example",
            "do-not-reply@shop.example",
            "mailer-daemon@shop.example",
            "postmaster@shop.example",
        ],
    )
    def test_to_an_address_nobody_reads(self, org_a, receive, sender):
        assert receive(_email(from_=sender), _mailbox(org_a)).created_case
        assert mail.outbox == []

    def test_to_the_orgs_own_address(self, org_a, receive):
        _mailbox(org_a, "sales@acme.com")
        receive(_email(from_="Sales@acme.com"), _mailbox(org_a))
        assert mail.outbox == []

    @override_settings(DEFAULT_FROM_EMAIL="CRM <crm@acme.com>")
    def test_to_the_address_the_server_sends_from(self, org_a, receive):
        receive(_email(from_="crm@acme.com"), _mailbox(org_a))
        assert mail.outbox == []

    def test_to_a_deactivated_contact(self, org_a, receive):
        Contact.objects.create(
            org=org_a, first_name="Pat", email="pat@example.com", is_active=False
        )
        receive(_email(), _mailbox(org_a))
        assert mail.outbox == []


@pytest.mark.django_db
class TestLimit:
    def _open(self, org, receive, count, mailbox=None):
        mailbox = mailbox or _mailbox(org)
        for n in range(count):
            receive(_email(n), mailbox)
        return mailbox

    def test_one_sender_gets_a_few_a_day(self, org_a, receive):
        self._open(org_a, receive, ACKNOWLEDGMENTS_PER_SENDER + 2)
        assert len(mail.outbox) == ACKNOWLEDGMENTS_PER_SENDER

    def test_a_second_address_does_not_add_to_it(self, org_a, receive):
        self._open(org_a, receive, ACKNOWLEDGMENTS_PER_SENDER)
        receive(_email(99), _mailbox(org_a, "other@acme.com"))
        assert len(mail.outbox) == ACKNOWLEDGMENTS_PER_SENDER

    def test_another_sender_is_still_acknowledged(self, org_a, receive):
        mailbox = self._open(org_a, receive, ACKNOWLEDGMENTS_PER_SENDER)
        receive(_email(99, from_="jo@example.com"), mailbox)
        assert mail.outbox[-1].to == ["jo@example.com"]

    def test_replies_to_a_ticket_do_not_count(self, org_a, receive):
        mailbox = self._open(org_a, receive, 1)
        for n in range(10, 10 + ACKNOWLEDGMENTS_PER_SENDER):
            receive(_email(n, headers=["In-Reply-To: <m0@example.com>"]), mailbox)
        receive(_email(99), mailbox)
        assert len(mail.outbox) == 2

    def test_yesterdays_tickets_do_not_count(self, org_a, receive):
        mailbox = self._open(org_a, receive, ACKNOWLEDGMENTS_PER_SENDER)
        EmailMessage.objects.update(
            created_at=datetime.now(timezone.utc) - timedelta(hours=25)
        )
        receive(_email(99), mailbox)
        assert len(mail.outbox) == ACKNOWLEDGMENTS_PER_SENDER + 1


@pytest.mark.django_db
class TestReadAgainWhenItRuns:
    """The task may run after the settings or the ticket changed."""

    @pytest.fixture
    def queued(self, org_a):
        mail.outbox.clear()
        mailbox = _mailbox(org_a)
        ingest(_email(), mailbox)
        return mailbox, EmailMessage.objects.get(direction="inbound")

    def _run(self, row, org):
        return send_ticket_acknowledgment(str(row.id), str(org.id))

    def test_it_sends(self, queued, org_a):
        assert self._run(queued[1], org_a) == 1

    @pytest.mark.parametrize("field", ["send_acknowledgment", "is_active"])
    def test_switched_off_since(self, queued, org_a, field):
        mailbox, row = queued
        InboundMailbox.objects.filter(pk=mailbox.pk).update(**{field: False})
        assert self._run(row, org_a) == 0
        assert mail.outbox == []

    def test_tickets_switched_off_since(self, queued, org_a):
        with patch("cases.tasks.module_is_available", return_value=False):
            assert self._run(queued[1], org_a) == 0
        assert mail.outbox == []

    def test_ticket_deleted_since(self, queued, org_a):
        row = queued[1]
        row.case.delete()
        assert self._run(row, org_a) == 0

    def test_another_orgs_id(self, queued, org_b):
        assert self._run(queued[1], org_b) == 0
        assert mail.outbox == []

    def test_a_failed_send_is_logged_without_the_address(self, queued, org_a, caplog):
        with patch(
            "cases.tasks.EmailMessage.send", side_effect=OSError("pat@example.com")
        ):
            assert self._run(queued[1], org_a) == 0
        assert "OSError" in caplog.text
        assert "pat@example.com" not in caplog.text
        assert not EmailMessage.objects.filter(direction="outbound").exists()


@pytest.mark.django_db
class TestSetting:
    def test_an_admin_switches_it_on_and_off(self, admin_client, org_a):
        made = admin_client.post(
            URL,
            {"address": "help@acme.com", "send_acknowledgment": True},
            format="json",
        )
        assert made.status_code == 201
        assert made.data["send_acknowledgment"] is True
        url = f"{URL}{made.data['id']}/"
        off = admin_client.put(url, {"send_acknowledgment": False}, format="json")
        assert off.data["send_acknowledgment"] is False
        # An edit that does not mention it leaves it alone.
        admin_client.put(url, {"send_acknowledgment": True}, format="json")
        admin_client.put(url, {"default_priority": "High"}, format="json")
        assert InboundMailbox.objects.get().send_acknowledgment is True

    def test_a_member_cannot(self, user_client, org_a):
        mailbox = _mailbox(org_a, send_acknowledgment=False)
        response = user_client.put(
            f"{URL}{mailbox.id}/", {"send_acknowledgment": True}, format="json"
        )
        assert response.status_code == 403
        mailbox.refresh_from_db()
        assert mailbox.send_acknowledgment is False

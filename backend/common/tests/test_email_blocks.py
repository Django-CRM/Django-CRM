"""Who no email goes to, and how an address gets on and off that list."""

import json
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.mail import EmailMessage
from rest_framework.test import APIClient

from accounts.models import Account
from common.email_blocks import (
    block,
    blocked_reason,
    make_optional,
    unsubscribe_url,
)
from common.models import EmailBlock
from contacts.models import Contact
from invoices.models import Estimate, Invoice
from invoices.tasks import send_payment_reminder

pytestmark = pytest.mark.django_db

PAT = "pat@example.com"
TOPIC = "arn:aws:sns:ap-south-1:123456789012:mail-events"
EVENTS = "/api/public/email/events/"


def _send(*to, optional_for=None, **extra):
    message = EmailMessage("Hi", "<html><body>Hello</body></html>", to=to, **extra)
    message.content_subtype = "html"
    if optional_for:
        make_optional(message, optional_for)
    return message.send()


class TestTheCheck:
    @pytest.mark.parametrize("reason", ["bounced", "complained"])
    def test_a_dead_address_gets_nothing(self, reason):
        block("Pat@Example.com ", reason)
        assert _send("Pat <PAT@example.com>") == 0
        assert mail.outbox == []

    def test_the_others_still_get_it(self):
        block(PAT, "bounced")
        _send("sam@example.com", PAT, cc=[PAT], bcc=["kim@example.com"])
        sent = mail.outbox[0]
        assert sent.recipients() == ["sam@example.com", "kim@example.com"]

    def test_an_unsubscribe_stops_only_optional_email_of_that_org(self, org_a, org_b):
        block(PAT, "unsubscribed", org=org_a)
        assert _send(PAT, optional_for=org_a) == 0
        assert _send(PAT, optional_for=org_b) == 1
        assert _send(PAT) == 1

    def test_optional_email_says_how_to_stop_it(self, org_a):
        _send(PAT, optional_for=org_a)
        sent = mail.outbox[0]
        url = unsubscribe_url(org_a, PAT)
        assert PAT not in url
        assert url in sent.body
        assert sent.body.endswith("</body></html>")
        assert sent.extra_headers["List-Unsubscribe"] == f"<{url}>"
        assert "One-Click" in sent.extra_headers["List-Unsubscribe-Post"]


class TestTheLink:
    def _path(self, org):
        url = unsubscribe_url(org, PAT)
        return url[url.index("/api/") :]

    def test_opening_it_changes_nothing(self, org_a):
        page = APIClient().get(self._path(org_a))
        assert page.status_code == 200
        assert org_a.name in page.content.decode()
        assert not EmailBlock.objects.exists()

    def test_it_stops_and_starts_again(self, org_a):
        client = APIClient()
        client.post(self._path(org_a), {"List-Unsubscribe": "One-Click"})
        client.post(self._path(org_a))
        assert blocked_reason(PAT, org_a) == "unsubscribed"
        assert blocked_reason(PAT) is None
        client.post(self._path(org_a), {"again": "1"})
        assert blocked_reason(PAT, org_a) is None

    def test_starting_again_does_not_clear_a_bounce(self, org_a):
        block(PAT, "bounced")
        APIClient().post(self._path(org_a), {"again": "1"})
        assert blocked_reason(PAT) == "bounced"

    def test_a_changed_link_is_refused(self, org_a):
        assert APIClient().post(self._path(org_a)[:-3] + "x/").status_code == 404


class TestWhatAmazonReports:
    @pytest.fixture(autouse=True)
    def topic(self, settings):
        settings.EMAIL_EVENTS_TOPIC_ARN = TOPIC

    def _post(self, event, topic=TOPIC, kind="Notification"):
        with patch("common.views.email_block_views.verify_sns_message"):
            return APIClient().post(
                EVENTS,
                json.dumps(
                    {"Type": kind, "TopicArn": topic, "Message": json.dumps(event)}
                ),
                content_type="text/plain",
            )

    def _bounce(self, kind, key="eventType"):
        return {
            key: "Bounce",
            "bounce": {
                "bounceType": kind,
                "bouncedRecipients": [{"emailAddress": "Pat <PAT@example.com>"}],
            },
        }

    @pytest.mark.parametrize("key", ["eventType", "notificationType"])
    def test_a_lasting_bounce_is_listed_once(self, key):
        for _ in range(2):
            assert self._post(self._bounce("Permanent", key)).status_code == 200
        row = EmailBlock.objects.get()
        assert (row.email, row.reason, row.org) == (PAT, "bounced", None)

    def test_a_full_mailbox_is_not(self):
        assert self._post(self._bounce("Transient")).status_code == 200
        assert not EmailBlock.objects.exists()

    def test_a_spam_report_is_listed(self):
        people = [{"emailAddress": PAT}]
        event = {
            "eventType": "Complaint",
            "complaint": {"complainedRecipients": people},
        }
        self._post(event)
        assert blocked_reason(PAT) == "complained"

    def test_not_spam_is_not_listed(self):
        complaint = {
            "complainedRecipients": [{"emailAddress": PAT}],
            "complaintFeedbackType": "not-spam",
        }
        self._post({"eventType": "Complaint", "complaint": complaint})
        assert not EmailBlock.objects.exists()

    def test_another_topic_is_refused(self):
        event = self._bounce("Permanent")
        assert self._post(event, topic=TOPIC + "2").status_code == 403
        assert not EmailBlock.objects.exists()

    def test_an_unsigned_message_is_refused(self):
        body = {
            "Type": "Notification",
            "TopicArn": TOPIC,
            "Message": json.dumps(self._bounce("Permanent")),
        }
        assert APIClient().post(EVENTS, body, format="json").status_code == 403
        assert not EmailBlock.objects.exists()

    def test_it_is_off_without_a_topic(self, settings):
        settings.EMAIL_EVENTS_TOPIC_ARN = ""
        assert self._post(self._bounce("Permanent")).status_code == 404

    def test_the_subscription_is_confirmed(self):
        with patch("common.views.email_block_views.confirm_subscription") as confirm:
            response = self._post({}, kind="SubscriptionConfirmation")
            assert response.status_code == 200
            other = self._post({}, topic=TOPIC + "2", kind="SubscriptionConfirmation")
            assert other.status_code == 403
        assert confirm.call_count == 1


class TestSendingByHand:
    @pytest.mark.parametrize(
        "model, path, number",
        [
            (Invoice, "/api/invoices/{}/send/", "invoice_title"),
            (Estimate, "/api/invoices/estimates/{}/send/", "title"),
        ],
    )
    def test_a_dead_address_is_said_before_sending(
        self, admin_client, org_a, model, path, number
    ):
        record = model.objects.create(
            org=org_a, client_name="Pat", client_email=PAT, **{number: "Roof"}
        )
        block(PAT, "bounced")
        refused = admin_client.post(path.format(record.pk))
        assert refused.status_code == 400
        assert PAT in refused.json()["message"]
        record.refresh_from_db()
        assert record.status == "Draft"
        EmailBlock.objects.all().delete()
        block(PAT, "unsubscribed", org=org_a)
        assert admin_client.post(path.format(record.pk)).status_code == 200

    def test_account_mail_names_who_cannot_be_written_to(self, admin_client, org_a):
        account = Account.objects.create(name="Acme", org=org_a)
        pat = Contact.objects.create(
            first_name="Pat", last_name="S", email=PAT, org=org_a, account=account
        )
        body = {
            "message_subject": "Hi",
            "message_body": "x",
            "recipients": [str(pat.pk)],
        }
        url = f"/api/accounts/{account.pk}/create_mail/"
        block(PAT, "unsubscribed", org=org_a)
        refused = admin_client.post(url, body, format="json")
        assert refused.status_code == 400
        assert PAT in str(refused.json())
        EmailBlock.objects.all().delete()
        assert admin_client.post(url, body, format="json").status_code == 200

    def test_a_reminder_not_sent_is_not_counted(self, org_a):
        invoice = Invoice.objects.create(
            org=org_a, client_name="Pat", client_email=PAT, status="Sent"
        )
        block(PAT, "unsubscribed", org=org_a)
        send_payment_reminder(str(invoice.pk), str(org_a.pk))
        invoice.refresh_from_db()
        assert invoice.reminder_count == 0
        assert mail.outbox == []
        EmailBlock.objects.all().delete()
        send_payment_reminder(str(invoice.pk), str(org_a.pk))
        assert "unsubscribe" in mail.outbox[0].body.lower()


class TestTheContactPage:
    def test_it_says_why_email_does_not_arrive(self, admin_client, org_a, org_b):
        pat = Contact.objects.create(
            first_name="Pat", last_name="S", email=PAT, org=org_a
        )

        def said():
            return admin_client.get(f"/api/contacts/{pat.pk}/").json()["email_blocked"]

        block(PAT, "unsubscribed", org=org_b)
        assert said() is None
        block(PAT, "unsubscribed", org=org_a)
        assert said() == "unsubscribed"
        # The same answer for both: the report may be about another org's email.
        for reason in ("bounced", "complained"):
            EmailBlock.objects.all().delete()
            block(PAT, reason)
            assert said() == "undeliverable"


class TestTheSecondChance:
    @pytest.fixture
    def pat(self, org_a):
        return Contact.objects.create(
            first_name="Pat", last_name="S", email=PAT, org=org_a
        )

    def _detail(self, client, pat):
        return client.get(f"/api/contacts/{pat.pk}/").json()

    def _unblock(self, client, pat):
        return client.post(f"/api/contacts/{pat.pk}/unblock-email/")

    def test_an_admin_can_clear_a_bounce_once(self, admin_client, pat):
        block(PAT, "bounced")
        assert self._detail(admin_client, pat)["can_unblock_email"] is True
        assert self._unblock(admin_client, pat).status_code == 200
        assert _send(PAT) == 1
        assert self._detail(admin_client, pat)["email_blocked"] is None

        block(PAT, "bounced")
        assert _send(PAT) == 0
        assert self._detail(admin_client, pat)["can_unblock_email"] is False
        assert self._unblock(admin_client, pat).status_code == 400
        assert _send(PAT) == 0

    def test_a_spam_report_stays(self, admin_client, pat):
        block(PAT, "bounced")
        block(PAT, "complained")
        assert self._detail(admin_client, pat)["can_unblock_email"] is False
        assert self._unblock(admin_client, pat).status_code == 400
        assert _send(PAT) == 0

    def test_an_unsubscribe_stays(self, admin_client, pat, org_a):
        block(PAT, "bounced")
        block(PAT, "unsubscribed", org=org_a)
        assert self._unblock(admin_client, pat).status_code == 200
        assert _send(PAT, optional_for=org_a) == 0

    def test_a_member_cannot(self, user_client, pat, user_profile):
        pat.assigned_to.add(user_profile)
        block(PAT, "bounced")
        assert self._detail(user_client, pat)["can_unblock_email"] is False
        assert self._unblock(user_client, pat).status_code == 403
        assert _send(PAT) == 0

    def test_another_orgs_contact_is_not_found(self, admin_client, org_b):
        other = Contact.objects.create(
            first_name="Pat", last_name="S", email=PAT, org=org_b
        )
        block(PAT, "bounced")
        assert self._unblock(admin_client, other).status_code == 404
        assert _send(PAT) == 0

    @pytest.mark.parametrize(
        "amazon, status",
        [("BOUNCE", 200), ("none", 200), ("COMPLAINT", 400), ("down", 400)],
    )
    def test_amazons_own_list(self, admin_client, pat, settings, amazon, status):
        from botocore.exceptions import ClientError

        settings.AWS_SES_CONFIGURATION_SET = "set"
        settings.AWS_SES_REGION_NAME = "ap-south-1"
        block(PAT, "bounced")
        with patch("common.email_blocks.boto3.client") as client:
            ses = client.return_value
            if amazon in ("none", "down"):
                code = "NotFoundException" if amazon == "none" else "Throttling"
                ses.get_suppressed_destination.side_effect = ClientError(
                    {"Error": {"Code": code}}, "GetSuppressedDestination"
                )
            else:
                ses.get_suppressed_destination.return_value = {
                    "SuppressedDestination": {"Reason": amazon}
                }
            assert self._unblock(admin_client, pat).status_code == status
        assert ses.delete_suppressed_destination.called is (amazon == "BOUNCE")
        assert _send(PAT) == (1 if status == 200 else 0)
        # A refusal does not use up the one chance.
        if amazon == "down":
            assert self._detail(admin_client, pat)["can_unblock_email"] is True


class TestTheInvite:
    def _add(self, client, email="new@example.com"):
        with patch("common.views.user_views.send_added_to_org_email.delay") as queued:
            body = {"email": email, "role": "USER"}
            response = client.post("/api/users/", body, format="json")
        return response, queued

    def test_a_person_added_is_told(self, admin_client, org_a, admin_user):
        from common.tasks import send_added_to_org_email

        response, queued = self._add(admin_client)
        assert response.status_code == 201, response.content
        send_added_to_org_email(*queued.call_args.args)
        sent = mail.outbox[0]
        assert sent.to == ["new@example.com"]
        assert org_a.name in sent.subject
        assert admin_user.email in sent.body
        assert "/login" in sent.body

    def test_a_refused_add_tells_nobody(self, admin_client, admin_user):
        response, queued = self._add(admin_client, admin_user.email)
        assert response.status_code == 400
        assert not queued.called

    def test_a_link_in_a_name_is_left_out(self, admin_client, org_a, admin_user):
        from common.tasks import send_added_to_org_email

        org_a.name = "Win at evil.example/prize"
        org_a.save()
        _, queued = self._add(admin_client)
        send_added_to_org_email(*queued.call_args.args)
        sent = mail.outbox[0]
        assert "evil.example" not in sent.subject + sent.body

    def test_they_are_limited(self, admin_client, monkeypatch):
        from django.core.cache import cache

        from common.throttles import SentEmailThrottle

        cache.clear()
        monkeypatch.setattr(SentEmailThrottle, "rate", "1/hour", raising=False)
        assert self._add(admin_client, "a@example.com")[0].status_code == 201
        assert self._add(admin_client, "b@example.com")[0].status_code == 429
        assert admin_client.get("/api/users/").status_code == 200
        cache.clear()

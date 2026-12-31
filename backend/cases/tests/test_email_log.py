"""A member's private address that logs their own email (`cases.inbound.personal`)."""

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account
from cases.inbound.parser import parse_raw_email
from cases.inbound.personal import SUFFIX_LENGTH, address_of, log_email, replace_address
from cases.inbound_views import _deliver_generated
from cases.models import Case, EmailMessage, InboundMailbox
from common.models import PersonalAccessToken, PortalAccessToken
from common.testing import set_modules_off
from contacts.models import Contact
from interactions.models import Interaction
from leads.models import Lead
from opportunity.models import Opportunity

URL = "/api/profile/email-log/"
DOMAIN = "in.example.test"


@pytest.fixture(autouse=True)
def configured(settings):
    settings.INBOUND_EMAIL_DOMAIN = DOMAIN


@pytest.fixture
def mailbox(user_profile):
    return replace_address(user_profile)


@pytest.fixture
def pat(org_a, regular_user):
    return Contact.objects.create(
        first_name="Pat",
        last_name="Lee",
        email="pat@acme.test",
        org=org_a,
        created_by=regular_user,
    )


def written(
    sender,
    to="pat@acme.test",
    *,
    cc="",
    subject="Your quote",
    body="Here it is.\n\nOn Mon, 5 Oct 2026, Pat wrote:\n> Please send it",
    message_id="<m1@example.test>",
    date="Mon, 05 Oct 2026 10:00:00 +0000",
    extra="",
):
    return parse_raw_email(
        f"From: Me <{sender}>\r\nTo: {to}\r\nCc: {cc}\r\nSubject: {subject}\r\n"
        f"Date: {date}\r\nMessage-ID: {message_id}\r\n{extra}\r\n{body}\r\n"
    )


@pytest.mark.django_db
class TestLogging:
    def test_an_email_is_logged_on_the_contact_it_was_written_to(
        self, mailbox, user_profile, regular_user, pat, org_a
    ):
        account = Account.objects.create(
            name="Acme", org=org_a, created_by=regular_user
        )
        account.contacts.add(pat)
        deal = Opportunity.objects.create(name="D", org=org_a, created_by=regular_user)
        deal.contacts.add(pat)
        assert (
            log_email(written(regular_user.email, "Pat <PAT@acme.test>"), mailbox) == ""
        )
        logged = Interaction.objects.get()
        assert (logged.kind, logged.direction, logged.home) == (
            "email",
            "outbound",
            "contact",
        )
        assert (logged.contact, logged.account, logged.opportunity) == (
            pat,
            account,
            deal,
        )
        assert logged.logged_by == user_profile
        assert (logged.subject, logged.body) == ("Your quote", "Here it is.")
        assert logged.occurred_at.isoformat() == "2026-10-05T10:00:00+00:00"
        # The stored row says only that something arrived.
        row = EmailMessage.objects.get()
        assert (row.from_address, row.subject, row.body_text) == ("", "", "")

    def test_a_lead_is_answered_by_it(self, mailbox, regular_user, org_a):
        lead = Lead.objects.create(
            first_name="Sam", email="sam@x.test", org=org_a, created_by=regular_user
        )
        assert log_email(written(regular_user.email, "sam@x.test"), mailbox) == ""
        lead.refresh_from_db()
        assert lead.first_response_at is not None
        assert Interaction.objects.get().home == "lead"

    def test_two_people_get_one_each_and_colleagues_none(
        self, mailbox, regular_user, admin_user, admin_profile, pat, org_a
    ):
        Contact.objects.create(
            first_name="A",
            last_name="B",
            email=admin_user.email,
            org=org_a,
            created_by=regular_user,
        )
        Lead.objects.create(
            first_name="Sam", email="sam@x.test", org=org_a, created_by=regular_user
        )
        email = written(
            regular_user.email,
            f"pat@acme.test, {admin_user.email}",
            cc="sam@x.test, pat@acme.test",
        )
        assert log_email(email, mailbox) == ""
        assert sorted(i.home for i in Interaction.objects.all()) == ["contact", "lead"]

    def test_its_writer_can_delete_it(self, mailbox, user_client, regular_user, pat):
        log_email(written(regular_user.email), mailbox)
        logged = Interaction.objects.get()
        listed = user_client.get(f"/api/interactions/?contact={pat.pk}").json()
        assert listed["interactions"][0]["can_edit"] is True
        response = user_client.delete(f"/api/interactions/{logged.pk}/")
        assert response.status_code in (200, 204)
        assert not Interaction.objects.exists()

    def test_the_same_email_twice_is_logged_once(self, mailbox, regular_user, pat):
        assert log_email(written(regular_user.email), mailbox) == ""
        assert log_email(written(regular_user.email), mailbox) == "already_received"
        assert Interaction.objects.count() == 1

    def test_somebody_else_cannot_log_through_it(self, mailbox, admin_user, pat):
        for sender in (admin_user.email, "stranger@evil.test", ""):
            email = written(sender, message_id=f"<{sender}1@x>")
            assert log_email(email, mailbox) == "not_owner"
        assert not Interaction.objects.exists()

    def test_a_forged_sender_is_refused(self, mailbox, regular_user, pat):
        email = written(regular_user.email)
        email.spam_verdict = "spoofed"
        assert log_email(email, mailbox) == "spoofed"
        assert not Interaction.objects.exists()

    def test_a_record_they_cannot_open_is_like_one_that_is_not_there(
        self, mailbox, regular_user, admin_user, pat
    ):
        Contact.objects.filter(pk=pat.pk).update(created_by=admin_user)
        assert log_email(written(regular_user.email), mailbox) == "no_match"
        assert not Interaction.objects.exists()

    def test_nobody_logs_after_leaving(self, mailbox, user_profile, regular_user, pat):
        user_profile.is_active = False
        user_profile.save()
        mailbox.refresh_from_db()
        assert log_email(written(regular_user.email), mailbox) == "inactive_owner"

    def test_a_forwarded_email_is_logged_as_received(self, mailbox, regular_user, pat):
        body = (
            "FYI\n\n---------- Forwarded message ---------\n"
            "From: Pat Lee <pat@acme.test>\nDate: Mon, 5 Oct 2026\n"
            "Subject: Price?\nTo: me\n\nHow much is it?"
        )
        email = written(
            regular_user.email, mailbox.address, subject="Fwd: Price?", body=body
        )
        assert log_email(email, mailbox) == ""
        logged = Interaction.objects.get()
        assert logged.direction == "inbound"
        assert (logged.subject, logged.body) == ("Price?", "How much is it?")

    def test_a_forward_to_a_customer_is_their_own_email(
        self, mailbox, regular_user, pat
    ):
        body = (
            "See below\n\n---------- Forwarded message ---------\n"
            "From: Other <other@z.test>\nSubject: Specs\n\nThe specs."
        )
        email = written(regular_user.email, subject="Fwd: Specs", body=body)
        assert log_email(email, mailbox) == ""
        assert Interaction.objects.get().direction == "outbound"

    def test_a_date_in_the_future_becomes_now(self, mailbox, regular_user, pat):
        email = written(regular_user.email, date="Mon, 05 Oct 2099 10:00:00 +0000")
        assert log_email(email, mailbox) == ""
        assert Interaction.objects.get().occurred_at <= timezone.now()

    def test_two_deals_are_not_guessed_between(self, mailbox, regular_user, pat, org_a):
        for name in "AB":
            deal = Opportunity.objects.create(
                name=name, org=org_a, created_by=regular_user
            )
            deal.contacts.add(pat)
        assert log_email(written(regular_user.email), mailbox) == ""
        assert Interaction.objects.get().opportunity is None

    def test_mail_reaches_it_through_the_shared_webhook(
        self, mailbox, regular_user, pat, org_a
    ):
        set_modules_off(org_a, "tickets", "leads")
        email = written(regular_user.email)
        assert _deliver_generated(email, mailbox.address, None) == "delivered"
        assert Interaction.objects.count() == 1
        assert not Case.objects.exists()


@pytest.mark.django_db
class TestAddress:
    def test_make_replace_and_remove(self, user_client, user_profile):
        assert user_client.get(URL).json() == {
            "available": True,
            "address": None,
            "last_received_at": None,
            "last_problem": None,
        }
        first = user_client.post(URL)
        assert first.status_code == 201
        address = first.json()["address"]
        local, domain = address.split("@")
        assert domain == DOMAIN
        assert len(local.rsplit("-", 1)[1]) == SUFFIX_LENGTH
        second = user_client.post(URL).json()["address"]
        assert second != address
        assert [m.address for m in InboundMailbox.objects.all()] == [second]
        assert user_client.delete(URL).json()["address"] is None
        assert not InboundMailbox.objects.exists()
        assert not PortalAccessToken.objects.filter(
            resource_type=PortalAccessToken.INBOUND_MAILBOX
        ).exists()

    @pytest.mark.parametrize("off", [(), ("tickets", "leads")])
    def test_it_goes_with_the_person(self, off, admin_client, regular_user, mailbox):
        """Theirs alone, so it never keeps them from being removed."""
        set_modules_off(mailbox.org, *off)
        response = admin_client.delete(f"/api/user/{regular_user.id}/")
        assert response.status_code == 200, response.content
        assert not InboundMailbox.objects.exists()
        assert not PortalAccessToken.objects.filter(
            resource_type=PortalAccessToken.INBOUND_MAILBOX
        ).exists()

    def test_it_says_why_the_last_email_was_not_logged(
        self, user_client, mailbox, regular_user, pat
    ):
        log_email(written("me@home.test"), mailbox)
        assert user_client.get(URL).json()["last_problem"] == "not_owner"
        log_email(written(regular_user.email, message_id="<m2@x>"), mailbox)
        state = user_client.get(URL).json()
        assert state["last_problem"] is None
        assert state["last_received_at"]

    def test_one_member_does_not_see_anothers(
        self, admin_client, admin_profile, mailbox, settings
    ):
        assert admin_client.get(URL).json()["address"] is None
        assert address_of(admin_profile) is None
        listed = admin_client.get("/api/cases/mailboxes/").json()["mailboxes"]
        assert listed == []
        detail = f"/api/cases/mailboxes/{mailbox.id}/"
        assert admin_client.get(detail).status_code == 404
        assert admin_client.delete(detail).status_code == 404

    def test_an_admin_cannot_make_one_as_a_mailbox(self, admin_client):
        response = admin_client.post(
            "/api/cases/mailboxes/",
            {"generate_address": True, "creates": "log"},
            format="json",
        )
        assert response.status_code == 400
        assert "creates" in response.json()["errors"]

    def test_a_server_without_a_domain(self, user_client, settings):
        settings.INBOUND_EMAIL_DOMAIN = ""
        assert user_client.get(URL).json()["available"] is False
        assert user_client.post(URL).status_code == 400

    @pytest.mark.parametrize("method", ["get", "post", "delete"])
    def test_no_token_manages_it(self, method, user_profile, mailbox):
        raw, _ = PersonalAccessToken.generate(profile=user_profile, name="all")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
        assert getattr(client, method)(URL).status_code == 403
        listed = client.get("/api/email-templates/")
        assert listed.status_code == 200
        assert listed.json()["log_address"] is None

    def test_signed_out(self, unauthenticated_client):
        assert unauthenticated_client.get(URL).status_code in (401, 403)

    def test_templates_carry_it(self, user_client, admin_client, mailbox):
        mine = user_client.get("/api/email-templates/").json()
        assert mine["log_address"] == mailbox.address
        assert admin_client.get("/api/email-templates/").json()["log_address"] is None

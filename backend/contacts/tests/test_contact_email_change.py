"""Who may change the email a customer signs in to the portal with.

The portal sends its code to the contact's email, so whoever chooses that
address can open the contact's tickets.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from rest_framework.test import APIClient

from accounts.models import Account
from cases.models import Case, CaseWatcher
from common.models import Comment, Notification, PersonalAccessToken
from common.portal_auth import mint_portal_token
from contacts.models import Contact


@pytest.fixture
def account(org_a, user_profile):
    account = Account.objects.create(name="Acme", org=org_a)
    account.assigned_to.add(user_profile)
    return account


@pytest.fixture
def contact(org_a, account):
    return Contact.objects.create(
        org=org_a,
        first_name="Pat",
        last_name="S",
        email="pat@acme.test",
        account=account,
    )


@pytest.fixture
def ticket(org_a, contact):
    ticket = Case.objects.create(
        org=org_a, name="Private", status="New", priority="Normal"
    )
    ticket.contacts.add(contact)
    return ticket


def _change(client, contact, email="new@acme.test"):
    response = client.patch(
        f"/api/contacts/{contact.id}/", {"email": email}, format="json"
    )
    contact.refresh_from_db()
    return response


@pytest.mark.django_db
class TestEmailChange:
    def test_refused_when_the_contact_has_a_ticket_the_member_cannot_open(
        self, user_client, contact, ticket
    ):
        response = _change(user_client, contact)
        assert response.status_code == 400
        assert "Ask an admin" in str(response.json())
        assert contact.email == "pat@acme.test"

    def test_put_is_refused_too(self, user_client, contact, ticket):
        response = user_client.put(
            f"/api/contacts/{contact.id}/",
            {"first_name": "Pat", "last_name": "S", "email": "new@acme.test"},
            format="json",
        )
        assert response.status_code == 400
        contact.refresh_from_db()
        assert contact.email == "pat@acme.test"

    def test_allowed_without_tickets(self, user_client, contact):
        assert _change(user_client, contact).status_code == 200
        assert contact.email == "new@acme.test"

    def test_allowed_when_the_member_can_open_every_ticket(
        self, user_client, user_profile, contact, ticket
    ):
        ticket.assigned_to.add(user_profile)
        assert _change(user_client, contact).status_code == 200

    def test_an_admin_may(self, admin_client, contact, ticket):
        assert _change(admin_client, contact).status_code == 200

    def test_the_same_address_is_not_a_change(self, user_client, contact, ticket):
        assert _change(user_client, contact, "PAT@acme.test").status_code == 200

    def test_a_token_that_cannot_read_tickets_may_not(
        self, admin_profile, contact, ticket
    ):
        def client(*scopes):
            raw, _ = PersonalAccessToken.generate(
                profile=admin_profile, name="t", scopes=list(scopes)
            )
            api = APIClient()
            api.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
            return api

        contacts_only = client("contacts:read", "contacts:write")
        assert _change(contacts_only, contact).status_code == 400
        with_cases = client("contacts:write", "cases:read")
        assert _change(with_cases, contact).status_code == 200


@pytest.mark.django_db
class TestMerge:
    """A merge moves the tickets to the kept contact's email."""

    @pytest.fixture
    def mine(self, org_a, account, regular_user):
        mine = Contact.objects.create(
            org=org_a, first_name="Pat", email="mine@acme.test", account=account
        )
        Contact.objects.filter(pk=mine.pk).update(created_by=regular_user)
        return mine

    def _merge(self, client, keep, lose):
        return client.post(
            f"/api/contacts/{keep.id}/merge/", {"merge_id": str(lose.id)}, format="json"
        )

    def test_refused_when_either_has_a_ticket_the_member_cannot_open(
        self, user_client, regular_user, contact, ticket, mine
    ):
        Contact.objects.filter(pk=contact.pk).update(created_by=regular_user)
        for keep, lose in ((mine, contact), (contact, mine)):
            response = self._merge(user_client, keep, lose)
            assert response.status_code == 400, response.content
        assert ticket.contacts.get() == contact

    def test_an_admin_may(self, admin_client, contact, ticket, mine):
        assert self._merge(admin_client, mine, contact).status_code == 200
        assert ticket.contacts.get() == mine

    def test_allowed_without_tickets(self, user_client, contact, mine):
        assert self._merge(user_client, contact, mine).status_code == 200


@pytest.mark.django_db
def test_a_portal_sign_in_ends_when_the_email_changes(contact, ticket):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {mint_portal_token(contact)}")
    url = f"/api/portal/cases/{ticket.id}/"
    assert api.get(url).status_code == 200

    Contact.objects.filter(pk=contact.pk).update(email="PAT@acme.test")
    assert api.get(url).status_code == 200

    Contact.objects.filter(pk=contact.pk).update(email="new@acme.test")
    assert api.get(url).status_code == 401


@pytest.mark.django_db
class TestCustomerMention:
    """Naming somebody in a customer's reply never opens the ticket to them."""

    def _reply(self, ticket, contact, profile):
        name = profile.user.email.split("@")[0]
        Comment.objects.create(
            org=ticket.org,
            content_type=ContentType.objects.get_for_model(Case),
            object_id=ticket.id,
            comment=f"@{name} please help",
            commented_by_contact=contact,
        )

    def _told(self, profile):
        return Notification.objects.filter(
            recipient=profile, verb="case.mentioned"
        ).exists()

    def test_somebody_who_cannot_open_it(self, ticket, contact, user_profile):
        self._reply(ticket, contact, user_profile)
        assert not CaseWatcher.objects.filter(case=ticket).exists()
        assert not self._told(user_profile)

    def test_an_assignee_is_told_but_does_not_start_watching(
        self, ticket, contact, user_profile
    ):
        ticket.assigned_to.add(user_profile)
        self._reply(ticket, contact, user_profile)
        assert self._told(user_profile)
        assert not CaseWatcher.objects.filter(case=ticket).exists()

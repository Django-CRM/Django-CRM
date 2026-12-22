"""Account mail reaches only contacts its sender can open."""

import pytest

from accounts.models import Account, AccountEmail
from contacts.models import Contact


@pytest.fixture
def account(org_a, regular_user):
    account = Account.objects.create(name="Acme", org=org_a)
    Account.objects.filter(pk=account.pk).update(created_by=regular_user)
    return account


@pytest.fixture
def contact(org_a, account):
    contact = Contact.objects.create(
        first_name="Cee", last_name="One", email="c1@example.com", org=org_a
    )
    account.contacts.add(contact)
    return contact


def _send(client, account, contact):
    return client.post(
        f"/api/accounts/{account.pk}/create_mail/",
        {
            "message_subject": "Hello",
            "message_body": "Body",
            "recipients": [str(contact.pk)],
        },
        format="json",
    )


@pytest.mark.django_db
class TestRecipientAccess:
    def test_a_contact_the_sender_cannot_open_is_refused(
        self, user_client, account, contact
    ):
        assert user_client.get(f"/api/contacts/{contact.pk}/").status_code == 404

        response = _send(user_client, account, contact)

        assert response.status_code == 400
        assert "Not a contact of this account" in str(response.json()["errors"])
        assert not AccountEmail.objects.exists()

    def test_a_contact_assigned_to_the_sender_is_mailed(
        self, user_client, user_profile, account, contact
    ):
        contact.assigned_to.add(user_profile)
        assert _send(user_client, account, contact).status_code == 200
        assert AccountEmail.objects.get().recipients.get() == contact

    def test_an_admin_mails_any_contact_of_the_account(
        self, admin_client, account, contact
    ):
        assert _send(admin_client, account, contact).status_code == 200

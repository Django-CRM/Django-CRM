"""Changing one record must not be a way to read, redirect or remove another."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Account
from cases.models import Case
from common import account_deletion
from common.models import Org, User
from contacts.models import Contact
from invoices.models import Estimate, Invoice, RecurringInvoice
from opportunity.models import Opportunity

pytestmark = pytest.mark.django_db


@pytest.fixture
def account(org_a, regular_user):
    return _by(Account.objects.create(org=org_a, name="Buyer"), regular_user)


@pytest.fixture
def contact(org_a, regular_user, account):
    return _by(
        Contact.objects.create(
            org=org_a, first_name="Dana", last_name="B", email="dana@buyer.example"
        ),
        regular_user,
    )


def _by(record, user):
    type(record).objects.filter(pk=record.pk).update(created_by=user)
    record.refresh_from_db()
    return record


def _ticket(org, account, user, **extra):
    case = Case.objects.create(
        org=org, name="T", status="New", priority="Low", account=account, **extra
    )
    return _by(case, user)


def _document(model, org, account, contact, user, **extra):
    extra.setdefault("title", "x") if model is not Invoice else None
    if model is Invoice:
        extra["invoice_title"] = "x"
    if model is RecurringInvoice:
        today = timezone.localdate()
        extra.update(frequency="MONTHLY", start_date=today, next_generation_date=today)
    return _by(
        model.objects.create(org=org, account=account, contact=contact, **extra), user
    )


class TestDeletingAnAccount:
    @pytest.mark.parametrize("kind", ["ticket", "deal"])
    @pytest.mark.parametrize("bulk", [False, True])
    def test_spares_what_the_person_may_not_delete(
        self, kind, bulk, user_client, admin_client, org_a, admin_user, account
    ):
        if kind == "ticket":
            record = _ticket(org_a, account, admin_user)
        else:
            deal = Opportunity.objects.create(org=org_a, name="D", account=account)
            record = _by(deal, admin_user)

        def delete(client):
            if bulk:
                body = {"ids": [str(account.pk)]}
                return client.post("/api/accounts/bulk/delete/", body, format="json")
            return client.delete(f"/api/accounts/{account.pk}/")

        delete(user_client)
        assert Account.objects.filter(pk=account.pk).exists()
        assert type(record).objects.filter(pk=record.pk).exists()
        assert delete(admin_client).status_code == 200
        assert not Account.objects.filter(pk=account.pk).exists()

    def test_still_takes_their_own(self, user_client, org_a, regular_user, account):
        _ticket(org_a, account, regular_user)
        assert user_client.delete(f"/api/accounts/{account.pk}/").status_code == 200


class TestSwitchingATicketOff:
    def test_an_assignee_may_not(self, user_client, org_a, admin_user, user_profile):
        case = _ticket(org_a, None, admin_user)
        case.assigned_to.add(user_profile)
        url = f"/api/cases/{case.pk}/"
        assert (
            user_client.patch(url, {"is_active": False}, format="json").status_code
            == 400
        )
        assert (
            user_client.patch(url, {"is_active": True}, format="json").status_code
            == 200
        )
        case.refresh_from_db()
        assert case.is_active

    def test_its_creator_and_an_admin_may(
        self, user_client, admin_client, org_a, regular_user
    ):
        case = _ticket(org_a, None, regular_user)
        url = f"/api/cases/{case.pk}/"
        assert (
            user_client.patch(url, {"is_active": False}, format="json").status_code
            == 200
        )
        assert (
            admin_client.patch(url, {"is_active": True}, format="json").status_code
            == 200
        )


class TestChangingAContactsEmail:
    def _change(self, client, contact):
        return client.patch(
            f"/api/contacts/{contact.pk}/", {"email": "me@other.example"}, format="json"
        ).status_code

    @pytest.mark.parametrize("model", [Invoice, Estimate, RecurringInvoice])
    def test_needs_the_documents_it_would_redirect(
        self, model, user_client, admin_client, org_a, admin_user, account, contact
    ):
        _document(model, org_a, account, contact, admin_user)
        assert self._change(user_client, contact) == 400
        assert self._change(admin_client, contact) == 200

    def test_is_free_when_nothing_is_redirected(
        self, user_client, org_a, admin_user, regular_user, account, contact
    ):
        _document(Invoice, org_a, account, contact, regular_user)
        _document(
            Estimate, org_a, account, contact, admin_user, client_email="c@b.example"
        )
        _document(Invoice, org_a, account, contact, admin_user, status="Cancelled")
        assert self._change(user_client, contact) == 200


@pytest.mark.parametrize(
    "model, path, key",
    [
        (Invoice, "/api/invoices/{}/", "invoice"),
        (Estimate, "/api/invoices/estimates/{}/", "estimate"),
    ],
)
def test_a_document_only_names_its_deal(
    model, path, key, user_client, org_a, admin_user, regular_user, account, contact
):
    deal = Opportunity.objects.create(org=org_a, name="D", account=account, amount=9)
    _by(deal, admin_user)
    record = _document(model, org_a, account, contact, regular_user, opportunity=deal)
    body = user_client.get(path.format(record.pk)).json()
    assert body.get(key, body)["opportunity"] == {"id": str(deal.pk), "name": "D"}


class TestRestoringAnOrganization:
    def test_a_member_leaving_later_does_not_take_it_over(
        self, admin_user, regular_user, org_a, admin_profile, user_profile
    ):
        admin = account_deletion.request_deletion(admin_user, [org_a.pk])
        account_deletion.request_deletion(regular_user, [org_a.pk])
        account_deletion.restore(account_deletion.restore_token(admin))
        org_a.refresh_from_db()
        assert (org_a.is_active, org_a.deletion_requested_by) == (True, None)
        User.objects.filter(pk=regular_user.pk).update(
            deletion_requested_at=timezone.now() - timedelta(days=31)
        )
        account_deletion.purge_due()
        assert Org.objects.filter(pk=org_a.pk).exists()

    def test_a_member_coming_back_can_work_until_it_goes(
        self, admin_user, regular_user, org_a, admin_profile, user_profile
    ):
        account_deletion.request_deletion(admin_user, [org_a.pk])
        member = account_deletion.request_deletion(regular_user, [org_a.pk])
        account_deletion.restore(account_deletion.restore_token(member))
        org_a.refresh_from_db()
        assert org_a.is_active
        assert org_a.deletion_requested_by == admin_user

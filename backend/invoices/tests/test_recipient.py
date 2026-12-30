"""Neither app fills in `client_email`, so a document goes to its contact."""

from io import StringIO

import pytest
from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from accounts.models import Account
from contacts.models import Contact
from invoices.models import (
    Estimate,
    Invoice,
    RecurringInvoice,
    RecurringInvoiceLineItem,
)

pytestmark = pytest.mark.django_db

SENDS = [("/api/invoices/", Invoice), ("/api/invoices/estimates/", Estimate)]


@pytest.fixture(autouse=True)
def eager(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True


@pytest.fixture
def account(org_a):
    return Account.objects.create(name="Acme", org=org_a)


@pytest.fixture
def ada(org_a):
    return Contact.objects.create(
        first_name="Ada", last_name="Buyer", email="ada@client.example", org=org_a
    )


def _document(model, org, account, contact, **extra):
    if model is Invoice:
        extra["invoice_title"] = "Work"
    return model.objects.create(org=org, account=account, contact=contact, **extra)


@pytest.mark.parametrize("url,model", SENDS)
def test_it_is_sent_to_the_contact_by_name(
    admin_client, org_a, account, ada, url, model
):
    document = _document(model, org_a, account, ada)
    assert admin_client.post(f"{url}{document.pk}/send/").status_code == 200
    document.refresh_from_db()
    assert document.status == "Sent"
    assert [m.to for m in mail.outbox] == [["ada@client.example"]]
    assert "Dear Ada Buyer," in mail.outbox[0].body


@pytest.mark.parametrize("url,model", SENDS)
def test_its_own_client_email_and_name_win(
    admin_client, org_a, account, ada, url, model
):
    document = _document(
        model, org_a, account, ada, client_email="ap@acme.example", client_name="Acme"
    )
    admin_client.post(f"{url}{document.pk}/send/")
    assert [m.to for m in mail.outbox] == [["ap@acme.example"]]
    assert "Dear Acme," in mail.outbox[0].body


@pytest.mark.parametrize("email", [None, ""])
@pytest.mark.parametrize("url,model", SENDS)
def test_with_nobody_to_send_to_it_stays_a_draft(
    admin_client, org_a, account, ada, url, model, email
):
    Contact.objects.filter(pk=ada.pk).update(email=email)
    document = _document(model, org_a, account, ada)
    response = admin_client.post(f"{url}{document.pk}/send/")
    assert response.status_code == 400
    assert "no email address" in response.json()["message"]
    document.refresh_from_db()
    assert (document.status, document.sent_at) == ("Draft", None)
    assert mail.outbox == []


@pytest.fixture
def schedule(org_a, account, ada):
    today = timezone.localdate()
    schedule = RecurringInvoice.objects.create(
        org=org_a,
        account=account,
        contact=ada,
        title="Monthly",
        start_date=today,
        next_generation_date=today,
        auto_send=True,
    )
    RecurringInvoiceLineItem.objects.create(
        recurring_invoice=schedule,
        org=org_a,
        name="Hosting",
        quantity="1",
        unit_price="50",
    )
    return schedule


def _generate(run_commits):
    out = StringIO()
    with run_commits(execute=True):
        call_command("generate_recurring_invoices", stdout=out)
    return out.getvalue().strip()


def test_a_schedule_emails_its_contact(schedule, django_capture_on_commit_callbacks):
    assert _generate(django_capture_on_commit_callbacks) == "1 invoices created"
    assert Invoice.objects.get().status == "Sent"
    assert [m.to for m in mail.outbox] == [["ada@client.example"]]
    assert _generate(django_capture_on_commit_callbacks) == "0 invoices created"


def test_a_schedule_with_nobody_to_email_leaves_a_draft(
    schedule, ada, django_capture_on_commit_callbacks
):
    Contact.objects.filter(pk=ada.pk).update(email="")
    _generate(django_capture_on_commit_callbacks)
    assert Invoice.objects.get().status == "Draft"
    assert mail.outbox == []

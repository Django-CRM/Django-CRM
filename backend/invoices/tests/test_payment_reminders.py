"""Which invoices get a payment reminder, on which day, and where it goes."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from common.testing import rls_org
from contacts.models import Contact
from invoices import tasks
from invoices.models import Estimate, Invoice
from invoices.tasks import process_payment_reminders, send_payment_reminder

DAY = timedelta(days=1)


def _invoice(org, due_in, **extra):
    fields = {
        "invoice_title": "Work",
        "status": "Sent",
        "currency": "USD",
        "client_email": "buyer@example.com",
        "due_date": timezone.localdate() + due_in * DAY,
        **extra,
    }
    with rls_org(org):
        return Invoice.objects.create(org=org, **fields)


def _reminded():
    with patch("invoices.tasks.send_payment_reminder.delay") as delay:
        count = process_payment_reminders()
    assert count == delay.call_count
    return {call.args[0] for call in delay.call_args_list}


def _sent(days_ago):
    return timezone.now() - days_ago * DAY


@pytest.mark.parametrize(
    "due_in,extra,due",
    [
        # Three days before and seven after are the model's defaults.
        (3, {}, True),
        (4, {}, False),
        (0, {}, False),
        (-6, {}, False),
        (-7, {}, True),
        # "Once" is once on each side of the due date.
        (2, {"last_reminder_sent": 1}, False),
        (-7, {"last_reminder_sent": 10}, True),
        (-30, {"last_reminder_sent": 23}, False),
        (-14, {"reminder_frequency": "WEEKLY", "last_reminder_sent": 7}, True),
        (-13, {"reminder_frequency": "WEEKLY", "last_reminder_sent": 6}, False),
        # One missed by over a week is let go; a weekly one keeps its days.
        (-14, {}, True),
        (-15, {}, False),
        (-120, {}, False),
        (-119, {"reminder_frequency": "WEEKLY"}, True),
        # No days on a side is no reminder on that side.
        (2, {"reminder_days_before": 0}, False),
        (-30, {"reminder_days_after": 0}, False),
        (-7, {"reminder_enabled": False}, False),
        (-7, {"status": "Draft"}, False),
        (-7, {"status": "Paid"}, False),
        (-7, {"client_email": ""}, False),
    ],
)
def test_when_a_reminder_is_due(org_a, due_in, extra, due):
    extra = dict(extra)
    if "last_reminder_sent" in extra:
        extra["last_reminder_sent"] = _sent(extra["last_reminder_sent"])
    invoice = _invoice(org_a, due_in, **extra)
    assert _reminded() == ({str(invoice.id)} if due else set())


def test_it_goes_to_the_contact_when_the_invoice_has_no_email(org_a):
    """Neither app fills in the invoice's own client email."""
    with rls_org(org_a):
        contact = Contact.objects.create(
            first_name="Dana", last_name="Buyer", email="dana@buyer.example", org=org_a
        )
    invoice = _invoice(org_a, -7, client_email="", contact=contact)
    assert _reminded() == {str(invoice.id)}

    send_payment_reminder(str(invoice.id), str(org_a.id))

    assert [m.to for m in mail.outbox] == [["dana@buyer.example"]]
    assert "7 days overdue" in mail.outbox[0].body
    with rls_org(org_a):
        invoice.refresh_from_db()
    assert invoice.reminder_count == 1
    assert _reminded() == set()


@pytest.mark.parametrize("days,status", [(365, 200), (366, 400)])
def test_the_settings_can_change_after_sending(admin_client, org_a, days, status):
    invoice = _invoice(org_a, 10)
    body = {
        "reminder_enabled": True,
        "reminder_days_before": days,
        "reminder_days_after": 0,
        "reminder_frequency": "WEEKLY",
    }
    response = admin_client.put(f"/api/invoices/{invoice.id}/", body, format="json")
    assert response.status_code == status, response.content
    with rls_org(org_a):
        invoice.refresh_from_db()
    saved = {name: getattr(invoice, name) for name in body}
    assert (saved == body) is (status == 200)


def test_the_daily_command_runs_all_three_jobs(org_a):
    invoice = _invoice(org_a, -7)
    with rls_org(org_a):
        estimate = Estimate.objects.create(
            org=org_a,
            title="Quote",
            status="Sent",
            currency="USD",
            expiry_date=timezone.localdate() - DAY,
        )
    out = StringIO()
    with patch("invoices.tasks.send_payment_reminder.delay") as delay:
        call_command("run_daily_invoice_jobs", stdout=out)
    assert delay.call_count == 1
    with rls_org(org_a):
        invoice.refresh_from_db()
        estimate.refresh_from_db()
    assert (invoice.status, estimate.status) == ("Overdue", "Expired")
    assert "1 invoice(s) marked overdue, 1 estimate(s) marked expired, 1 rem" in (
        out.getvalue()
    )


def test_one_orgs_data_does_not_stop_the_others(org_a, org_b):
    _invoice(org_a, -7)
    other = _invoice(org_b, -7)
    real = tasks._queue_reminders

    def work(org):
        if org == org_a:
            raise OverflowError("date value out of range")
        return real(org)

    with patch.object(tasks, "_queue_reminders", work):
        assert _reminded() == {str(other.pk)}


def test_a_number_saved_before_the_limit_is_read_as_the_limit(org_a):
    invoice = _invoice(org_a, 8, reminder_days_before=2_000_000)
    assert _reminded() == {str(invoice.pk)}


def test_two_runs_on_one_day_send_one_email(org_a):
    invoice = _invoice(org_a, -7)
    for _ in range(2):
        send_payment_reminder(str(invoice.pk), str(org_a.pk))
    invoice.refresh_from_db()
    assert (len(mail.outbox), invoice.reminder_count) == (1, 1)


def test_one_that_could_not_be_sent_is_tried_again(org_a):
    invoice = _invoice(org_a, -7)
    with patch("invoices.tasks.EmailMessage.send", side_effect=OSError):
        send_payment_reminder(str(invoice.pk), str(org_a.pk))
    invoice.refresh_from_db()
    assert (invoice.last_reminder_sent, invoice.reminder_count) == (None, 0)
    send_payment_reminder(str(invoice.pk), str(org_a.pk))
    assert len(mail.outbox) == 1

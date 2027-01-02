"""Figures, statuses and owners that used to drift from what had happened."""

import datetime as dt
from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.models import Account
from contacts.models import Contact
from invoices.models import (
    Estimate,
    Invoice,
    InvoiceLineItem,
    RecurringInvoice,
    RecurringInvoiceLineItem,
)
from invoices.tasks import (
    check_expired_estimates,
    check_overdue_invoices,
    generate_recurring_invoices,
)

pytestmark = pytest.mark.django_db

DASHBOARD = "/api/invoices/reports/dashboard/"
REVENUE = "/api/invoices/reports/revenue/"
LATER = "2099-12-31"


@pytest.fixture
def client_of(org_a):
    account = Account.objects.create(name="Acme", org=org_a)
    contact = Contact.objects.create(
        first_name="A", last_name="B", email="c@example.com", org=org_a
    )
    return {"account": account, "contact": contact, "org": org_a}


@pytest.fixture
def yesterday():
    return timezone.localdate() - dt.timedelta(days=1)


def _invoice(client_of, price, **fields):
    """Lines go on a draft; the status asked for is set once it has them."""
    status = fields.pop("status", "Sent")
    invoice = Invoice.objects.create(invoice_title="I", **client_of, **fields)
    InvoiceLineItem.objects.create(
        invoice=invoice, name="x", quantity=1, unit_price=price, org=invoice.org
    )
    invoice.recalculate_totals()
    invoice.status = status
    invoice.save()
    return invoice


def _pay(client, invoice, amount, day):
    response = client.post(
        f"/api/invoices/{invoice.pk}/payments/",
        {"amount": amount, "payment_date": str(day), "payment_method": "CASH"},
        format="json",
    )
    assert response.status_code in (200, 201), response.content


def test_only_issued_invoices_count_as_billed_or_owed(admin_client, client_of):
    _invoice(client_of, "100")
    _invoice(client_of, "900", status="Cancelled")
    _invoice(client_of, "50", status="Draft")
    body = admin_client.get(DASHBOARD).json()
    assert Decimal(body["summary"]["total_due"]) == 100
    assert Decimal(body["summary"]["total_invoiced"]) == 100
    assert Decimal(body["recent_activity"]["invoiced_30d"]) == 100
    assert Decimal(admin_client.get(REVENUE).json()["total"]["invoiced"]) == 100


def test_money_counts_on_the_day_it_was_paid(admin_client, client_of):
    today = timezone.localdate()
    long_ago = today - dt.timedelta(days=150)
    _pay(admin_client, _invoice(client_of, "1000"), "600", today)
    _pay(admin_client, _invoice(client_of, "500"), "500", long_ago)
    report = admin_client.get(REVENUE).json()
    assert Decimal(report["total"]["revenue"]) == 1100
    months = {r["period"]: Decimal(r["revenue"]) for r in report["data"]}
    assert months[str(today.replace(day=1))] == 600
    assert months[str(long_ago.replace(day=1))] == 500
    recent = admin_client.get(DASHBOARD).json()["recent_activity"]
    assert Decimal(recent["revenue_30d"]) == 600
    totals = admin_client.get("/api/invoices/").json()["totals"]
    assert Decimal(totals["paid_this_quarter"]) == 600


def _schedule(client_of, **fields):
    today = timezone.localdate()
    schedule = RecurringInvoice.objects.create(
        title="R",
        frequency="MONTHLY",
        is_active=True,
        **{"start_date": today, "next_generation_date": today, **fields},
        **client_of,
    )
    RecurringInvoiceLineItem.objects.create(
        recurring_invoice=schedule,
        name="x",
        quantity=1,
        unit_price=10,
        org=schedule.org,
    )
    return schedule


def _seen_by(client):
    return client.get("/api/invoices/").json()["count"]


def test_a_schedules_invoices_belong_to_whoever_owns_it(
    user_client, client_of, regular_user, user_profile
):
    mine = _schedule(client_of)
    RecurringInvoice.objects.filter(pk=mine.pk).update(created_by=regular_user)
    _schedule(client_of).assigned_to.add(user_profile)
    _schedule(client_of)
    assert generate_recurring_invoices() == 3
    assert _seen_by(user_client) == 2


def test_an_invoice_made_from_another_document_keeps_its_people(
    admin_client, user_client, client_of, user_profile
):
    estimate = Estimate.objects.create(title="E", status="Accepted", **client_of)
    estimate.assigned_to.add(user_profile)
    url = f"/api/invoices/estimates/{estimate.pk}/convert/"
    assert admin_client.post(url).status_code == 201
    assert _seen_by(user_client) == 1
    made = Invoice.objects.get()
    Invoice.objects.filter(pk=made.pk).update(invoice_title="t" * 100)
    copied = admin_client.post(f"/api/invoices/{made.pk}/duplicate/")
    assert copied.status_code == 201
    assert _seen_by(user_client) == 2


def test_a_late_run_still_bills_the_last_period(client_of, yesterday):
    last = _schedule(
        client_of,
        start_date=yesterday,
        next_generation_date=yesterday,
        end_date=yesterday,
    )
    assert generate_recurring_invoices() == 1
    last.refresh_from_db()
    assert last.next_generation_date > last.end_date
    RecurringInvoice.objects.filter(pk=last.pk).update(
        next_generation_date=timezone.localdate()
    )
    assert generate_recurring_invoices() == 0
    last.refresh_from_db()
    assert not last.is_active


@pytest.mark.parametrize(
    ("before", "fields", "after"),
    [
        ("Draft", {}, "Draft"),
        ("Sent", {"sent_at": True}, "Sent"),
        ("Viewed", {"sent_at": True, "viewed_at": True}, "Viewed"),
    ],
)
def test_a_later_expiry_date_reopens_an_estimate(
    admin_client, client_of, yesterday, before, fields, after
):
    estimate = Estimate.objects.create(
        title="E",
        status=before,
        issue_date=yesterday,
        expiry_date=yesterday,
        **dict.fromkeys(fields, timezone.now()),
        **client_of,
    )
    check_expired_estimates()
    estimate.refresh_from_db()
    assert estimate.status == ("Draft" if before == "Draft" else "Expired")
    url = f"/api/invoices/estimates/{estimate.pk}/"
    admin_client.put(url, {"notes": "n"}, format="json")
    estimate.refresh_from_db()
    assert estimate.status == ("Draft" if before == "Draft" else "Expired")
    assert (
        admin_client.put(url, {"expiry_date": LATER}, format="json").status_code == 200
    )
    estimate.refresh_from_db()
    assert estimate.status == after


def test_a_later_due_date_ends_overdue(admin_client, client_of, yesterday):
    invoice = _invoice(client_of, "100", due_date=yesterday, sent_at=timezone.now())
    check_overdue_invoices()
    url = f"/api/invoices/{invoice.pk}/"
    admin_client.put(url, {"notes": "n"}, format="json")
    invoice.refresh_from_db()
    assert invoice.status == "Overdue"
    assert admin_client.put(url, {"due_date": LATER}, format="json").status_code == 200
    invoice.refresh_from_db()
    assert invoice.status == "Sent"


def test_a_drafts_due_date_follows_its_terms_unless_chosen(admin_client, client_of):
    change = {"payment_terms": "NET_15", "issue_date": "2027-06-01"}
    followed = _invoice(client_of, "1", status="Draft", issue_date=dt.date(2027, 1, 1))
    chosen = _invoice(
        client_of,
        "1",
        status="Draft",
        issue_date=dt.date(2027, 1, 1),
        due_date=dt.date(2027, 9, 9),
    )
    for invoice in (followed, chosen):
        url = f"/api/invoices/{invoice.pk}/"
        assert admin_client.put(url, change, format="json").status_code == 200
        invoice.refresh_from_db()
    assert followed.due_date == dt.date(2027, 6, 16)
    assert chosen.due_date == dt.date(2027, 9, 9)


def test_an_amount_too_large_to_store_is_refused(admin_client, client_of):
    body = {
        "invoice_title": "Big",
        "account_id": str(client_of["account"].pk),
        "contact_id": str(client_of["contact"].pk),
        "client_name": "A",
        "client_email": "a@example.com",
        "line_items": [{"name": "x", "quantity": "1000", "unit_price": "9999999999"}],
    }
    response = admin_client.post("/api/invoices/", body, format="json")
    assert response.status_code == 400
    assert "too large" in str(response.json())
    assert Invoice.objects.count() == 0

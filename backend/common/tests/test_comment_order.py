"""A record's comments and attachments come newest first.

The ids here run against the creation dates, as random ids are free to do.
"""

import uuid
from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from accounts.models import Account
from cases.models import Case
from common.models import Attachments, Comment
from contacts.models import Contact
from invoices.models import Invoice
from leads.models import Lead
from opportunity.models import Opportunity
from projects.models import Project
from tasks.models import Task

pytestmark = pytest.mark.django_db
NEWEST_FIRST = ["3", "2", "1", "0"]

RECORDS = {
    "lead": (Lead, {"title": "L", "status": "assigned"}, "/api/leads/"),
    "contact": (Contact, {"first_name": "A", "last_name": "B"}, "/api/contacts/"),
    "account": (Account, {"name": "A"}, "/api/accounts/"),
    "deal": (Opportunity, {"name": "D", "stage": "PROSPECTING"}, "/api/opportunities/"),
    "ticket": (
        Case,
        {"name": "T", "status": "New", "priority": "Normal"},
        "/api/cases/",
    ),
    "task": (Task, {"title": "T", "status": "New", "priority": "Low"}, "/api/tasks/"),
    "project": (Project, {"name": "P"}, "/api/projects/"),
}


def _add_history(record, profile):
    """Four comments and four attachments, "3" the newest with the lowest id."""
    about = {
        "content_type": ContentType.objects.get_for_model(type(record)),
        "object_id": record.pk,
        "org": profile.org,
    }
    for n in range(4):
        written = timezone.now() - timedelta(days=4 - n)
        for model, fields in (
            (Comment, {"comment": str(n), "commented_by": profile}),
            (Attachments, {"file_name": str(n), "attachment": "a.txt"}),
        ):
            row = model.objects.create(id=uuid.UUID(int=9 - n), **about, **fields)
            model.objects.filter(pk=row.pk).update(created_at=written)


def _comments(body):
    return [row["comment"] for row in body["comments"]]


def _files(body):
    return [row["file_name"] for row in body["attachments"]]


@pytest.fixture(params=RECORDS)
def record_url(request, org_a, admin_profile):
    model, fields, url = RECORDS[request.param]
    if model is Project:
        fields = {**fields, "account": Account.objects.create(name="A", org=org_a)}
    record = model.objects.create(org=org_a, **fields)
    _add_history(record, admin_profile)
    return f"{url}{record.pk}/"


def test_a_record_lists_them_newest_first(admin_client, record_url):
    body = admin_client.get(record_url).json()
    # A project's page nests its record; the others answer flat.
    body = body if "comments" in body else body["project"]

    assert _comments(body) == NEWEST_FIRST
    assert _files(body) == NEWEST_FIRST


def test_posting_a_comment_answers_with_it_first(admin_client, record_url):
    response = admin_client.post(record_url, {"comment": "new"}, format="json")

    assert response.status_code in (200, 201), response.content
    assert _comments(response.json()) == ["new", *NEWEST_FIRST]
    assert _files(response.json()) == NEWEST_FIRST


def test_an_invoice_lists_them_newest_first(admin_client, org_a, admin_profile):
    account = Account.objects.create(name="Buyer", org=org_a)
    contact = Contact.objects.create(first_name="A", last_name="B", org=org_a)
    invoice = Invoice.objects.create(
        invoice_title="I", account=account, contact=contact, org=org_a
    )
    _add_history(invoice, admin_profile)

    body = admin_client.get(f"/api/invoices/{invoice.pk}/").json()

    assert _comments(body) == NEWEST_FIRST
    assert _files(body) == NEWEST_FIRST

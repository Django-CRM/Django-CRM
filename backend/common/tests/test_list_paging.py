"""The record lists come newest first, and `offset` leads through every page.

The ids here run against the creation dates, as random ids are free to do.
"""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Account
from cases.models import Case
from common.models import Activity, Document
from contacts.models import Contact
from leads.models import Lead
from opportunity.models import Opportunity

pytestmark = pytest.mark.django_db
COUNT = 7

LISTS = {
    "leads": (
        Lead,
        lambda n: {"title": n, "status": "assigned"},
        lambda body: (body["open_leads"]["open_leads"], body["open_leads"]["offset"]),
    ),
    "closed leads": (
        Lead,
        lambda n: {"title": n, "status": "closed"},
        lambda body: (
            body["close_leads"]["close_leads"],
            body["close_leads"]["offset"],
        ),
    ),
    "deals": (
        Opportunity,
        lambda n: {"name": n, "stage": "PROSPECTING"},
        lambda body: (body["opportunities"], body["offset"]),
    ),
    "accounts": (
        Account,
        lambda n: {"name": n},
        lambda body: (
            body["active_accounts"]["open_accounts"],
            body["active_accounts"]["offset"],
        ),
    ),
    "inactive accounts": (
        Account,
        lambda n: {"name": n, "is_active": False},
        lambda body: (
            body["closed_accounts"]["close_accounts"],
            body["closed_accounts"]["offset"],
        ),
    ),
    "contacts": (
        Contact,
        lambda n: {"first_name": n, "last_name": "Rao"},
        lambda body: (body["results"], body["offset"]),
    ),
    "tickets": (
        Case,
        lambda n: {"name": n, "status": "New", "priority": "Normal"},
        lambda body: (body["cases"], body["offset"]),
    ),
    "documents": (
        Document,
        lambda n: {"title": n, "status": "active", "document_file": "a.txt"},
        lambda body: (
            body["documents_active"]["documents_active"],
            body["documents_active"]["offset"],
        ),
    ),
    "archived documents": (
        Document,
        lambda n: {"title": n, "status": "inactive", "document_file": "a.txt"},
        lambda body: (
            body["documents_inactive"]["documents_inactive"],
            body["documents_inactive"]["offset"],
        ),
    ),
}
URLS = {
    Lead: "/api/leads/",
    Opportunity: "/api/opportunities/",
    Account: "/api/accounts/",
    Contact: "/api/contacts/",
    Case: "/api/cases/",
    Document: "/api/documents/",
}


def _make(model, values, org, same_moment=False):
    """`COUNT` records, their ids newest first."""
    start = timezone.now() - timedelta(days=1)
    made = []
    for n in range(COUNT):
        row = model.objects.create(
            id=uuid.UUID(int=COUNT - n), org=org, **values(f"Row {n}")
        )
        when = start if same_moment else start + timedelta(minutes=n)
        model.objects.filter(pk=row.pk).update(created_at=when)
        made.append(str(row.pk))
    return made[::-1]


def _walk(client, url, read):
    """Every id the list gives when each page is asked for at the last one's
    `offset`."""
    seen, offset = [], 0
    for _page in range(COUNT + 1):
        response = client.get(url, {"limit": 3, "offset": offset})
        assert response.status_code == 200, response.content
        rows, offset = read(response.json())
        seen += [row["id"] for row in rows]
        if offset is None:
            return seen
    pytest.fail(f"The pages never end: {seen}")


@pytest.mark.parametrize("name", LISTS)
def test_every_page_in_order(name, admin_client, org_a):
    model, values, read = LISTS[name]
    newest_first = _make(model, values, org_a)
    assert _walk(admin_client, URLS[model], read) == newest_first


@pytest.mark.parametrize("name", LISTS)
def test_records_of_one_moment_come_once_each(name, admin_client, org_a):
    model, values, read = LISTS[name]
    made = _make(model, values, org_a, same_moment=True)
    assert _walk(admin_client, URLS[model], read) == sorted(made, reverse=True)


@pytest.mark.parametrize("name", LISTS)
def test_an_empty_list_starts_at_nothing(name, admin_client):
    model, _values, read = LISTS[name]
    assert read(admin_client.get(URLS[model]).json()) == ([], 0)


def test_a_tickets_activity_pages_in_order(admin_client, org_a):
    case = Case.objects.create(org=org_a, name="T", status="New", priority="Low")
    Activity.objects.all().delete()
    newest_first = _make(
        Activity,
        lambda n: {
            "action": "UPDATE",
            "entity_type": "Case",
            "entity_id": case.pk,
            "entity_name": n,
        },
        org_a,
    )

    def read(body):
        return body["activities"], body["offset"]

    url = f"/api/cases/{case.pk}/activities/"
    assert _walk(admin_client, url, read) == newest_first

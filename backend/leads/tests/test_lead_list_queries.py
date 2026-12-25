"""The leads list asks the database the same number of questions however many
leads, assignees and teams are on the page."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from common.models import Teams
from contacts.models import Contact
from leads.models import Lead


def _add_leads(count, org, *people):
    for _ in range(count):
        n = Lead.objects.count()
        lead = Lead.objects.create(
            first_name=f"Lead {n}",
            email=f"lead{n}@example.com",
            org=org,
            created_by=people[0].user,
            first_response_by=people[0],
        )
        lead.assigned_to.add(*people)
        lead.contacts.add(Contact.objects.create(first_name=f"C{n}", org=org))
        team = Teams.objects.create(name=f"Team {n}", org=org)
        team.users.add(*people)
        lead.teams.add(team)


@pytest.mark.django_db
def test_more_leads_ask_no_more_queries(
    admin_client, admin_profile, user_profile, org_a
):
    def queries():
        with CaptureQueriesContext(connection) as asked:
            response = admin_client.get("/api/leads/")
        assert response.status_code == 200
        return len(asked), response.json()["open_leads"]["open_leads"]

    _add_leads(1, org_a, admin_profile, user_profile)
    few, _ = queries()
    _add_leads(4, org_a, admin_profile, user_profile)
    many, rows = queries()

    assert len(rows) == 5
    assert all(len(r["assigned_to"]) == 2 and r["contacts"] for r in rows)
    assert all(len(r["teams"][0]["users"]) == 2 for r in rows)
    assert many == few

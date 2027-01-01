"""Switching a lead or deal off hides it from everybody's board, so it takes the
right to delete it. Tickets have had the same rule for longer."""

import pytest

from leads.models import Lead
from opportunity.models import Opportunity


@pytest.fixture(params=["leads", "opportunities"])
def assigned(request, org_a, admin_user, user_profile):
    if request.param == "leads":
        record = Lead.objects.create(title="L", email="l@example.com", org=org_a)
    else:
        record = Opportunity.objects.create(name="D", stage="PROSPECTING", org=org_a)
    type(record).objects.filter(pk=record.pk).update(created_by=admin_user)
    record.assigned_to.add(user_profile)
    return f"/api/{request.param}/{record.pk}/", record


@pytest.mark.django_db
def test_an_assignee_may_edit_but_not_switch_off(user_client, admin_client, assigned):
    url, record = assigned
    off = {"is_active": False}
    refused = user_client.patch(url, off, format="json")
    assert refused.status_code == 400
    record.refresh_from_db()
    assert record.is_active
    # The phone sends the value back with every edit.
    same = user_client.patch(url, {"is_active": True}, format="json")
    assert same.status_code == 200
    assert admin_client.patch(url, off, format="json").status_code == 200
    record.refresh_from_db()
    assert not record.is_active


@pytest.mark.django_db
def test_its_creator_may(user_client, regular_user, assigned):
    url, record = assigned
    type(record).objects.filter(pk=record.pk).update(created_by=regular_user)
    assert (
        user_client.patch(url, {"is_active": False}, format="json").status_code == 200
    )

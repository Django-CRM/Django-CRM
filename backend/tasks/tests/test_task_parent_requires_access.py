"""A task may be linked only to a record its editor can open."""

import uuid

import pytest

from accounts.models import Account
from cases.models import Case
from leads.models import Lead
from opportunity.models import Opportunity
from tasks.models import Task

BODY = {"title": "Follow up", "status": "New", "priority": "Low"}
PARENTS = ("account", "opportunity", "case", "lead")


def _parent(kind, org, **fields):
    if kind == "account":
        return Account.objects.create(name="Acme", org=org, **fields)
    if kind == "opportunity":
        return Opportunity.objects.create(
            name="Renewal", stage="PROSPECTING", org=org, **fields
        )
    if kind == "case":
        return Case.objects.create(
            name="Printer", status="New", priority="Normal", org=org, **fields
        )
    return Lead.objects.create(
        first_name="Pat", last_name="Lee", email="pat@example.com", org=org, **fields
    )


def _own(record, user):
    type(record).objects.filter(pk=record.pk).update(created_by=user)


@pytest.mark.django_db
@pytest.mark.parametrize("kind", PARENTS)
class TestTaskParent:
    def test_hidden_parent_reads_as_an_unknown_id(self, user_client, org_a, kind):
        hidden = _parent(kind, org_a)
        unknown = uuid.uuid4()

        refused = user_client.post(
            "/api/tasks/", {**BODY, kind: str(hidden.pk)}, format="json"
        )
        missing = user_client.post(
            "/api/tasks/", {**BODY, kind: str(unknown)}, format="json"
        )

        assert refused.status_code == missing.status_code == 400
        assert refused.json()["errors"][kind][0].replace(
            str(hidden.pk), ""
        ) == missing.json()["errors"][kind][0].replace(str(unknown), "")
        assert not Task.objects.exists()

    def test_visible_parent_is_linked(self, user_client, regular_user, org_a, kind):
        record = _parent(kind, org_a)
        _own(record, regular_user)

        response = user_client.post(
            "/api/tasks/", {**BODY, kind: str(record.pk)}, format="json"
        )

        assert response.status_code == 200, response.content
        assert getattr(Task.objects.get(), f"{kind}_id") == record.pk

    def test_admin_links_any_parent(self, admin_client, org_a, kind):
        record = _parent(kind, org_a)
        response = admin_client.post(
            "/api/tasks/", {**BODY, kind: str(record.pk)}, format="json"
        )
        assert response.status_code == 200, response.content

    @pytest.mark.parametrize("verb", ["put", "patch"])
    def test_editing_cannot_move_a_task_to_a_hidden_parent(
        self, user_client, regular_user, org_a, kind, verb
    ):
        hidden = _parent(kind, org_a)
        task = Task.objects.create(org=org_a, **BODY)
        _own(task, regular_user)

        response = getattr(user_client, verb)(
            f"/api/tasks/{task.pk}/", {**BODY, kind: str(hidden.pk)}, format="json"
        )

        assert response.status_code == 400
        task.refresh_from_db()
        assert getattr(task, f"{kind}_id") is None

    @pytest.mark.parametrize("verb", ["put", "patch"])
    def test_a_parent_already_on_the_task_can_be_sent_back(
        self, user_client, user_profile, org_a, kind, verb
    ):
        """An assignee may edit the task without being able to open its parent."""
        hidden = _parent(kind, org_a)
        task = Task.objects.create(org=org_a, **{**BODY, kind: hidden})
        task.assigned_to.add(user_profile)

        response = getattr(user_client, verb)(
            f"/api/tasks/{task.pk}/",
            {
                **BODY,
                "title": "Renamed",
                kind: str(hidden.pk),
                "assigned_to": [str(user_profile.pk)],
            },
            format="json",
        )

        assert response.status_code == 200, response.content
        task.refresh_from_db()
        assert task.title == "Renamed"
        assert getattr(task, f"{kind}_id") == hidden.pk

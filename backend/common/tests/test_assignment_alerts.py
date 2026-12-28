"""Task and ticket assignment alerts, and which alerts reach a phone.

`common.alerts` tells whoever is newly put on a task or a ticket, on every
path that assigns one, and never the person who did it. Each kind of alert has
its own phone switch; the in-app notification is always written.
"""

import pytest
from django.contrib.contenttypes.models import ContentType

from cases.models import Case, CaseWatcher, RoutingRule
from cases.tasks import _dispatch_breach
from common import alerts
from common.models import Comment, DeviceToken, Notification, Profile, Teams, User
from common.push import push_switch
from common.tasks import update_team_users
from common.testing import restore_rls_context
from common.tests.export_personas import make_personas
from invoices.models import EstimateApproval, EstimateApprovalRule
from invoices.proposals import notify_declined
from invoices.tests.test_estimate_approvals import _decide, _estimate, _request
from tasks.models import Task

TASKS = "/api/tasks/"
CASES = "/api/cases/"
SWITCHES = ("task_alerts_push", "ticket_alerts_push", "estimate_alerts_push")


def _member(org, name, *, active=True, user_active=True):
    user = User.objects.create_user(
        email=f"{name.lower()}@example.com",
        password="x",
        name=name,
        is_active=user_active,
    )
    return Profile.objects.create(user=user, org=org, role="USER", is_active=active)


@pytest.fixture
def asha(org_a):
    return _member(org_a, "Asha")


@pytest.fixture
def ravi(org_a):
    return _member(org_a, "Ravi")


@pytest.fixture
def pushes(monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "push_configured", lambda: True)
    monkeypatch.setattr(
        alerts.send_push,
        "delay",
        lambda profile_id, title, body, link, verb="": sent.append(
            (profile_id, body, link, verb)
        ),
    )
    return sent


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


def _phone(profile):
    return DeviceToken.objects.create(
        org=profile.org,
        user=profile.user,
        token=f"tok-{profile.pk}",
        platform="android",
    )


def _told(verb):
    rows = Notification.objects.filter(verb=verb).select_related("recipient")
    return sorted(row.recipient.user.name for row in rows)


def _create(client, kind, people):
    """A task or ticket made through the API, and its id."""
    ids = [str(p.pk) for p in people]
    if kind == "task":
        body = {
            "title": "Call Acme",
            "status": "New",
            "priority": "Low",
            "assigned_to": ids,
        }
        response = client.post(TASKS, body, format="json")
        assert response.status_code in (200, 201), response.content
        return Task.objects.get(title="Call Acme")
    body = {
        "name": "Printer jam",
        "status": "New",
        "priority": "Low",
        "assigned_to": ids,
    }
    response = client.post(CASES, body, format="json")
    assert response.status_code in (200, 201), response.content
    return Case.objects.get(name="Printer jam")


KINDS = [
    ("task", "task.assigned", TASKS, "/tasks/"),
    ("case", "case.assigned", CASES, "/tickets/"),
]


@pytest.mark.parametrize("kind,verb,url,path", KINDS)
class TestAssignment:
    def test_creating_tells_everyone_but_the_creator(
        self, admin_client, admin_profile, asha, ravi, kind, verb, url, path
    ):
        record = _create(admin_client, kind, [asha, ravi, admin_profile])
        assert _told(verb) == ["Asha", "Ravi"]
        row = Notification.objects.filter(verb=verb).first()
        assert row.link == f"{path}{record.pk}"
        assert row.entity_name in ("Call Acme", "Printer jam")
        assert row.actor == admin_profile
        assert row.org_id == admin_profile.org_id

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_an_edit_tells_only_who_was_added(
        self, admin_client, asha, ravi, kind, verb, url, path, method
    ):
        record = _create(admin_client, kind, [asha])
        Notification.objects.all().delete()
        body = {
            "title": "Call Acme",
            "name": "Printer jam",
            "status": "New",
            "priority": "High",
            "assigned_to": [str(asha.pk), str(ravi.pk)],
        }
        response = getattr(admin_client, method)(
            f"{url}{record.pk}/", body, format="json"
        )
        assert response.status_code == 200, response.content
        assert set(record.assigned_to.all()) == {asha, ravi}
        assert _told(verb) == ["Ravi"]

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_saving_the_same_people_tells_nobody(
        self, admin_client, asha, kind, verb, url, path, method
    ):
        record = _create(admin_client, kind, [asha])
        Notification.objects.all().delete()
        body = {
            "title": "Call Acme",
            "name": "Printer jam",
            "status": "New",
            "priority": "High",
            "assigned_to": [str(asha.pk)],
        }
        response = getattr(admin_client, method)(
            f"{url}{record.pk}/", body, format="json"
        )
        assert response.status_code == 200, response.content
        assert _told(verb) == []

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_an_edit_can_take_everyone_off(
        self, admin_client, asha, kind, verb, url, path, method
    ):
        record = _create(admin_client, kind, [asha])
        body = {
            "title": "Call Acme",
            "name": "Printer jam",
            "status": "New",
            "priority": "Low",
            "assigned_to": [],
        }
        response = getattr(admin_client, method)(
            f"{url}{record.pk}/", body, format="json"
        )
        assert response.status_code == 200, response.content
        assert record.assigned_to.count() == 0

    def test_a_bulk_edit_tells_nobody(self, admin_client, asha, kind, verb, url, path):
        record = _create(admin_client, kind, [])
        response = admin_client.post(
            f"{url}bulk/update/",
            {"ids": [str(record.pk)], "fields": {"assigned_to": [str(asha.pk)]}},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert list(record.assigned_to.all()) == [asha]
        assert _told(verb) == []

    def test_joining_a_team_tells_nobody(
        self, admin_client, org_a, asha, kind, verb, url, path
    ):
        record = _create(admin_client, kind, [])
        team = Teams.objects.create(name="Desk", org=org_a)
        team.users.add(asha)
        record.teams.add(team)
        update_team_users(str(team.pk), str(org_a.pk))
        restore_rls_context()
        assert list(record.assigned_to.all()) == [asha]
        assert _told(verb) == []

    def test_someone_who_cannot_sign_in_is_not_told(
        self, admin_client, org_a, kind, verb, url, path
    ):
        gone = _member(org_a, "Gone", user_active=False)
        record = _create(admin_client, kind, [])
        record.assigned_to.add(gone)
        assert _told(verb) == []

    def test_outside_a_request_everyone_is_told(
        self, admin_client, asha, kind, verb, url, path
    ):
        record = _create(admin_client, kind, [])
        record.assigned_to.add(asha)
        assert _told(verb) == ["Asha"]
        assert Notification.objects.get(verb=verb).actor is None

    def test_it_reaches_the_phone_of_someone_who_has_one(
        self, admin_client, asha, ravi, pushes, commit, kind, verb, url, path
    ):
        _phone(asha)
        with commit():
            record = _create(admin_client, kind, [asha, ravi])
        what = (
            "New task assigned: Call Acme"
            if kind == "task"
            else "New ticket assigned: Printer jam"
        )
        assert pushes == [(str(asha.pk), what, f"{path}{record.pk}", verb)]

    def test_the_switch_stops_the_push_and_not_the_notification(
        self, admin_client, asha, pushes, commit, kind, verb, url, path
    ):
        _phone(asha)
        setattr(asha, push_switch(verb), False)
        asha.save()
        with commit():
            _create(admin_client, kind, [asha])
        assert pushes == []
        assert _told(verb) == ["Asha"]


class TestTicketPaths:
    def test_a_routing_rule_tells_whoever_it_picks(self, admin_client, org_a, asha):
        rule = RoutingRule.objects.create(
            org=org_a, name="All", strategy="direct", is_active=True, priority_order=1
        )
        rule.target_assignees.add(asha)
        record = _create(admin_client, "case", [])
        assert list(record.assigned_to.all()) == [asha]
        assert _told("case.assigned") == ["Asha"]

    def test_an_escalation_that_reassigns_tells_the_new_person(
        self, admin_client, asha, ravi, org_a
    ):
        record = _create(admin_client, "case", [asha])
        Notification.objects.all().delete()
        _dispatch_breach(
            record, "reassign", ravi, None, org_a.pk, "first_response", False
        )
        assert list(record.assigned_to.all()) == [ravi]
        assert _told("case.assigned") == ["Ravi"]


class TestMentions:
    def _comment(self, admin_client, admin_profile, body, watching=None):
        case = _create(admin_client, "case", [])
        if watching:
            CaseWatcher.objects.create(org=case.org, case=case, profile=watching)
        Comment.objects.create(
            comment=body,
            content_type=ContentType.objects.get_for_model(Case),
            object_id=case.pk,
            commented_by=admin_profile,
            org=case.org,
        )
        return case

    def test_a_mention_is_pushed_without_the_comment(
        self, admin_client, admin_profile, asha, pushes, commit
    ):
        admin_profile.user.name = "Priya"
        admin_profile.user.save()
        _phone(asha)
        with commit():
            case = self._comment(admin_client, admin_profile, "@asha the code is 1234")
        assert pushes == [
            (
                str(asha.pk),
                "Priya mentioned you on Printer jam",
                f"/tickets/{case.pk}",
                "case.mentioned",
            )
        ]

    def test_a_comment_on_a_watched_ticket_stays_in_the_app(
        self, admin_client, admin_profile, asha, pushes, commit
    ):
        _phone(asha)
        with commit():
            self._comment(admin_client, admin_profile, "Looking now", watching=asha)
        assert _told("case.commented") == ["Asha"]
        assert pushes == []


class TestEstimates:
    @pytest.fixture
    def people(self, org_a):
        return make_personas(org_a)

    def test_asking_and_deciding_reach_the_phone(self, org_a, people, pushes, commit):
        creator, admin = people["creator"], people["admin"]
        for person in (creator, admin):
            _phone(person.profile)
        EstimateApprovalRule.objects.create(org=org_a, name="All")
        estimate = _estimate(org_a, creator)
        with commit():
            _request(creator, estimate, note="Please hurry")
        with commit():
            _decide(admin, EstimateApproval.objects.get(), "approve")
        number = estimate.estimate_number
        assert pushes == [
            (
                str(admin.profile.pk),
                f"{alerts.person_name(creator.profile)} asked you to approve "
                f"estimate {number}",
                "/invoices/approvals",
                "estimate.approval_requested",
            ),
            (
                str(creator.profile.pk),
                f"{alerts.person_name(admin.profile)} approved estimate {number}",
                "/invoices/approvals",
                "estimate.approval_approved",
            ),
        ]

    @pytest.mark.parametrize(
        "client_name,said", [("Dana  Buyer", "Dana Buyer"), ("", "The client")]
    )
    def test_the_clients_no_reaches_the_phone(
        self, org_a, people, pushes, commit, client_name, said
    ):
        creator = people["creator"]
        _phone(creator.profile)
        estimate = _estimate(org_a, creator)
        estimate.client_name = client_name
        with commit():
            notify_declined(estimate)
        assert [(who, body) for who, body, _, _ in pushes] == [
            (
                str(creator.profile.pk),
                f"{said} declined estimate {estimate.estimate_number}",
            )
        ]


def test_a_ticket_import_tells_nobody(org_a, admin_profile, asha):
    from cases.services.csv_import import commit_rows

    rows = (
        f"name,status,priority,assigned_emails\nPrinter jam,New,Low,{asha.user.email}\n"
    )
    result = commit_rows(rows.encode(), org_a, admin_profile)
    assert result["created"] == 1, result
    assert list(Case.objects.get().assigned_to.all()) == [asha]
    assert _told("case.assigned") == []


class TestSwitches:
    @pytest.mark.parametrize("name", SWITCHES)
    def test_on_by_default_and_set_only_by_the_member(
        self, user_client, user_profile, admin_profile, name
    ):
        assert user_client.get("/api/profile/").json()["user_obj"][name] is True
        assert user_client.get("/api/auth/profile/").json()[name] is True
        response = user_client.patch("/api/profile/", {name: False}, format="json")
        assert response.status_code == 200, response.content
        assert response.json()["user_obj"][name] is False
        user_profile.refresh_from_db()
        admin_profile.refresh_from_db()
        assert getattr(user_profile, name) is False
        assert getattr(admin_profile, name) is True
        others = [s for s in (*SWITCHES, "lead_alerts_push") if s != name]
        assert all(getattr(user_profile, other) for other in others)

    @pytest.mark.parametrize("name", SWITCHES)
    def test_not_a_boolean_is_refused(self, user_client, user_profile, name):
        response = user_client.patch("/api/profile/", {name: "maybe"}, format="json")
        assert response.status_code == 400
        user_profile.refresh_from_db()
        assert getattr(user_profile, name) is True

    def test_each_kind_of_alert_has_its_own_switch(self):
        assert push_switch("lead.assigned") == "lead_alerts_push"
        assert push_switch("task.assigned") == "task_alerts_push"
        assert push_switch("case.mentioned") == "ticket_alerts_push"
        assert push_switch("estimate.accepted") == "estimate_alerts_push"

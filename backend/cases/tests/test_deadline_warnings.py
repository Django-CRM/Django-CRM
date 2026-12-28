"""Warnings before a ticket's deadline, and what an escalation tells people."""

from datetime import UTC, datetime, time, timedelta
from io import StringIO

import pytest
from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from business_hours.models import BusinessCalendar
from cases import tasks
from cases.models import Case, EscalationPolicy
from common.models import Activity, DeviceToken, Notification, Org, Profile, User
from conftest import restore_rls_context, rls_org

pytestmark = pytest.mark.django_db

POLICIES_URL = "/api/cases/escalation-policies/"


def scan():
    try:
        return tasks.scan_for_breached_cases()
    finally:
        restore_rls_context()


@pytest.fixture
def asha(org_a):
    user = User.objects.create_user(email="asha@test.com", password="x")
    return Profile.objects.create(user=user, org=org_a, role="USER", is_active=True)


def _policy(org, **fields):
    fields = {"priority": "Urgent", "warn_minutes": 30} | fields
    with rls_org(org):
        return EscalationPolicy.objects.create(org=org, **fields)


def _ticket(org, *people, minutes_old=0, **fields):
    """Urgent: a reply is due in 60 minutes and a resolution in 240."""
    age = {
        "created_at": timezone.now() - timedelta(minutes=minutes_old),
        "updated_at": fields.pop("updated_at", timezone.now()),
    }
    fields = {"name": "Printer broken", "status": "New", "priority": "Urgent"} | fields
    with rls_org(org):
        case = Case.objects.create(org=org, **fields)
        case.assigned_to.set(people)
        Case.objects.filter(pk=case.pk).update(**age)
        Notification.objects.all().delete()
        case.refresh_from_db()
    return case


def _told(verb="case.due_soon"):
    rows = Notification.objects.filter(verb=verb)
    return sorted((n.recipient.user.email, n.data["deadline"]) for n in rows)


class TestWarning:
    def test_the_assignee_is_told_once(self, org_a, asha, admin_profile):
        _policy(org_a)
        case = _ticket(org_a, asha, minutes_old=35)
        assert scan() == 1
        assert _told() == [("asha@test.com", "first_response")]
        note = Notification.objects.get(verb="case.due_soon")
        assert note.link == f"/tickets/{case.pk}"
        assert note.entity_name == "Printer broken"
        due = datetime.fromisoformat(note.data["due_at"])
        assert due == case.created_at + timedelta(hours=1)
        assert scan() == 0
        assert len(_told()) == 1

    @pytest.mark.parametrize(
        ("minutes_old", "told"),
        [(25, []), (35, ["first_response"]), (65, []), (215, ["resolution"])],
    )
    def test_only_inside_the_warning(self, org_a, asha, minutes_old, told):
        _policy(org_a)
        _ticket(org_a, asha, minutes_old=minutes_old)
        scan()
        assert [half for _, half in _told()] == told

    def test_each_deadline_warns_on_its_own(self, org_a, asha):
        _policy(org_a)
        case = _ticket(org_a, asha, minutes_old=35)
        scan()
        Case.objects.filter(pk=case.pk).update(
            created_at=timezone.now() - timedelta(minutes=215),
            first_response_at=timezone.now(),
        )
        scan()
        assert _told() == [
            ("asha@test.com", "first_response"),
            ("asha@test.com", "resolution"),
        ]

    def test_an_answered_ticket_is_not_warned_about(self, org_a, asha):
        _policy(org_a)
        _ticket(org_a, asha, minutes_old=35, first_response_at=timezone.now())
        assert scan() == 0

    @pytest.mark.parametrize("status", ["Closed", "Rejected", "Duplicate"])
    def test_a_finished_ticket_is_not(self, org_a, asha, status):
        _policy(org_a)
        case = _ticket(org_a, asha, minutes_old=35)
        Case.objects.filter(pk=case.pk).update(status=status)
        assert scan() == 0

    def test_nor_one_waiting_on_the_customer(self, org_a, asha):
        _policy(org_a)
        _ticket(org_a, asha, minutes_old=35, sla_paused_at=timezone.now())
        assert scan() == 0

    def test_nor_sample_data(self, org_a, asha):
        _policy(org_a)
        _ticket(org_a, asha, minutes_old=35, is_sample=True)
        assert scan() == 0

    @pytest.mark.parametrize(
        "fields", [{"warn_minutes": None}, {"is_active": False}, {"priority": "High"}]
    )
    def test_no_warning_without_a_policy_that_asks(self, org_a, asha, fields):
        _policy(org_a, **fields)
        _ticket(org_a, asha, minutes_old=35)
        assert scan() == 0

    def test_nobody_on_it_tells_the_admins(self, org_a, asha, admin_profile):
        _policy(org_a)
        _ticket(org_a, minutes_old=35)
        scan()
        assert _told() == [(admin_profile.user.email, "first_response")]

    def test_someone_who_left_counts_as_nobody(self, org_a, asha, admin_profile):
        _policy(org_a)
        _ticket(org_a, asha, minutes_old=35)
        Profile.objects.filter(pk=asha.pk).update(is_active=False)
        scan()
        assert _told() == [(admin_profile.user.email, "first_response")]

    def test_tickets_switched_off_warns_nobody(self, org_a, asha):
        _policy(org_a)
        _ticket(org_a, asha, minutes_old=35)
        Org.objects.filter(pk=org_a.pk).update(modules_off=["tickets"])
        assert scan() == 0

    def test_a_new_priority_warns_again(self, org_a, asha):
        _policy(org_a)
        case = _ticket(org_a, asha, minutes_old=35)
        scan()
        case.refresh_from_db()
        case.priority = "High"
        case.save()
        case.refresh_from_db()
        assert case.first_response_warned_at is None

    def test_it_counts_business_hours(self, org_a, asha, monkeypatch):
        """Opened 16:40 on Friday with an hour to reply: due 09:40 on Monday,
        so half an hour is left at 09:10 and not at any time in the weekend."""
        BusinessCalendar.objects.create(
            org=org_a,
            name="Office",
            timezone="UTC",
            is_default=True,
            **{
                f"{day}_{edge}": at
                for day in ("monday", "tuesday", "wednesday", "thursday", "friday")
                for edge, at in (("open", time(9)), ("close", time(17)))
            },
        )
        _policy(org_a)
        case = _ticket(org_a, asha)
        Case.objects.filter(pk=case.pk).update(
            created_at=datetime(2026, 12, 18, 16, 40, tzinfo=UTC)
        )
        for day, hour, minute, warned in [
            (19, 12, 0, 0),
            (21, 9, 5, 0),
            (21, 9, 15, 1),
        ]:
            now = datetime(2026, 12, day, hour, minute, tzinfo=UTC)
            monkeypatch.setattr(timezone, "now", lambda now=now: now)
            assert scan() == warned, now

    def test_another_org_is_its_own(self, org_a, org_b, asha):
        _policy(org_b)
        _ticket(org_a, asha, minutes_old=35)
        assert scan() == 0

    def test_it_reaches_the_phone_unless_switched_off(
        self, org_a, asha, monkeypatch, django_capture_on_commit_callbacks
    ):
        sent = []
        monkeypatch.setattr(tasks, "push_configured", lambda: True)
        monkeypatch.setattr(
            "common.alerts.send_push.delay", lambda *a, **kw: sent.append((a, kw))
        )
        DeviceToken.objects.create(org=org_a, user=asha.user, token="t")
        _policy(org_a)
        _ticket(org_a, asha, minutes_old=35)
        with django_capture_on_commit_callbacks(execute=True):
            scan()
        assert [a[2] for a, _ in sent] == ["Reply due soon: Printer broken"]
        Profile.objects.filter(pk=asha.pk).update(ticket_alerts_push=False)
        _ticket(org_a, asha, minutes_old=35)
        with django_capture_on_commit_callbacks(execute=True):
            assert scan() == 1
        assert len(sent) == 1


class TestOverdue:
    def test_the_target_gets_a_notice_and_an_email_that_say_so(
        self, org_a, asha, monkeypatch
    ):
        monkeypatch.setattr(tasks.send_overdue_email, "delay", tasks.send_overdue_email)
        _policy(org_a, first_response_target=asha)
        case = _ticket(org_a, minutes_old=90, name="<b>Broken</b>")
        assert scan() == 1
        assert _told("case.overdue") == [("asha@test.com", "first_response")]
        message = mail.outbox[-1]
        assert message.to == ["asha@test.com"]
        assert message.subject == "Ticket overdue: <b>Broken</b>"
        assert "has not had a first reply" in message.body
        assert "&lt;b&gt;Broken&lt;/b&gt;" in message.body
        assert f"/tickets/{case.pk}" in message.body

    def test_old_news_is_left_alone_until_somebody_touches_it(self, org_a, asha):
        """The first scan after a long silence must not raise every old ticket."""
        _policy(org_a, first_response_target=asha, resolution_target=asha)
        days_ago = timezone.now() - timedelta(days=3)
        case = _ticket(org_a, minutes_old=5 * 24 * 60, updated_at=days_ago)
        assert scan() == 0
        assert not Activity.objects.filter(action="ESCALATED").exists()
        Case.objects.filter(pk=case.pk).update(updated_at=timezone.now())
        assert scan() == 1

    def test_sample_data_never_escalates(self, org_a, asha):
        _policy(org_a, first_response_target=asha)
        _ticket(org_a, minutes_old=90, is_sample=True)
        assert scan() == 0


class TestOrgsVisited:
    def _marked(self, org):
        return Org.objects.get(pk=org.pk).has_escalations

    def test_an_org_without_a_policy_is_visited_once(self, org_a, monkeypatch):
        assert self._marked(org_a)
        scan()
        assert not self._marked(org_a)
        visited = []
        monkeypatch.setattr(tasks, "set_rls_context", visited.append)
        scan()
        assert visited == []

    def test_a_saved_policy_brings_it_back(self, org_a, asha):
        scan()
        policy = _policy(org_a, is_active=False)
        assert not self._marked(org_a)
        with rls_org(org_a):
            policy.is_active = True
            policy.save()
        assert self._marked(org_a)
        _ticket(org_a, asha, minutes_old=35)
        assert scan() == 1
        assert self._marked(org_a)


def test_the_command_runs_the_scan(org_a, asha):
    _policy(org_a)
    _ticket(org_a, asha, minutes_old=35)
    out = StringIO()
    try:
        call_command("check_ticket_deadlines", stdout=out)
    finally:
        restore_rls_context()
    assert out.getvalue() == "1 warning(s) and escalation(s)\n"


class TestSetting:
    def test_an_admin_sets_and_clears_it(self, admin_client):
        made = admin_client.post(
            POLICIES_URL, {"priority": "High", "warn_minutes": 30}, format="json"
        )
        assert made.status_code == 201, made.content
        assert made.json()["warn_minutes"] == 30
        url = f"{POLICIES_URL}{made.json()['id']}/"
        cleared = admin_client.put(url, {"warn_minutes": None}, format="json")
        assert cleared.json()["warn_minutes"] is None

    def test_a_member_cannot(self, user_client):
        body = {"priority": "High", "warn_minutes": 30}
        assert user_client.post(POLICIES_URL, body, format="json").status_code == 403

    @pytest.mark.parametrize("bad", [0, 4, 1441, -5, "soon"])
    def test_out_of_range_is_refused(self, admin_client, bad):
        body = {"priority": "Low", "warn_minutes": bad}
        res = admin_client.post(POLICIES_URL, body, format="json")
        assert res.status_code == 400
        assert "warn_minutes" in res.json()["errors"]

    @pytest.mark.parametrize(("minutes", "status"), [(59, 201), (60, 400)])
    def test_it_must_be_shorter_than_the_target(self, admin_client, minutes, status):
        body = {"priority": "Urgent", "warn_minutes": minutes}
        res = admin_client.post(POLICIES_URL, body, format="json")
        assert res.status_code == status

    def test_shortening_the_target_below_it_is_refused(self, admin_client, org_a):
        policy = _policy(org_a, priority="High", warn_minutes=120)
        url = f"{POLICIES_URL}{policy.pk}/"
        res = admin_client.put(url, {"first_response_hours": 2}, format="json")
        assert res.status_code == 400
        assert "2 hours" in str(res.json()["errors"]["warn_minutes"])
        res = admin_client.put(url, {"first_response_hours": 3}, format="json")
        assert res.status_code == 200

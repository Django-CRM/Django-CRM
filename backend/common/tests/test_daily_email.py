"""The morning email: who gets it, when, what is in it, and turning it off."""

from datetime import UTC, datetime, timedelta
from unittest import mock

import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from common import daily_email
from common.daily_email import send_due, unsubscribe_token
from common.models import Org, Profile, User
from common.tasks import set_rls_context
from leads.models import Lead
from tasks.models import Task

pytestmark = pytest.mark.django_db

# 08:30 in Kolkata and 03:00 in London, on the same day. Past, so nobody the
# fixtures create joined on it.
MORNING = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)
TODAY = MORNING.date()


@pytest.fixture(autouse=True)
def _kolkata(org_a, org_b, settings):
    settings.DOMAIN_NAME = "https://api.example.com"
    settings.FRONTEND_URL = "https://app.example.com"
    Org.objects.filter(pk=org_a.pk).update(timezone="Asia/Kolkata")
    Org.objects.filter(pk=org_b.pk).update(timezone="Europe/London")
    Profile.objects.update(created_at=MORNING - timedelta(days=5))


def _task(org, *people, due=TODAY, title="Call Asha", **extra):
    set_rls_context(org.pk)
    task = Task.objects.create(
        title=title,
        status=extra.pop("status", "New"),
        priority="Medium",
        due_date=due,
        org=org,
        **extra,
    )
    task.assigned_to.add(*people)
    return task


def _recipients():
    return sorted(m.to[0] for m in mail.outbox)


class TestWhoAndWhen:
    def test_goes_to_the_person_it_is_assigned_to_and_nobody_else(
        self, org_a, admin_profile, user_profile
    ):
        task = _task(org_a, user_profile)
        assert send_due(MORNING) == (1, 0)
        message = mail.outbox[0]
        assert message.to == [user_profile.user.email]
        assert message.subject == "1 thing to do today"
        html = message.alternatives[0].content
        for body in (message.body, html):
            assert "Call Asha" in body
            assert f"https://app.example.com/tasks/{task.id}" in body

    def test_a_task_you_made_and_gave_to_nobody_is_yours(self, org_a, user_profile):
        _task(org_a, created_by=user_profile.user)
        assert send_due(MORNING) == (1, 0)
        assert _recipients() == [user_profile.user.email]

    def test_a_task_you_made_for_somebody_else_is_theirs(
        self, org_a, admin_profile, user_profile
    ):
        _task(org_a, user_profile, created_by=admin_profile.user)
        send_due(MORNING)
        assert _recipients() == [user_profile.user.email]

    @pytest.mark.parametrize(
        ("hour", "sent"), [(1, 0), (2, 0), (3, 1), (5, 1), (6, 0), (12, 0)]
    )
    def test_only_in_the_orgs_own_morning(self, org_a, user_profile, hour, sent):
        # Kolkata is 5:30 ahead: 02:00 UTC is 07:30 there, 06:00 is 11:30.
        _task(org_a, user_profile)
        assert send_due(MORNING.replace(hour=hour)) == (sent, 0)

    def test_each_org_in_its_own_morning(self, org_a, org_b, user_profile, profile_b):
        _task(org_a, user_profile)
        _task(org_b, profile_b)
        send_due(MORNING)
        assert _recipients() == [user_profile.user.email]
        send_due(MORNING.replace(hour=8))
        assert _recipients() == sorted([user_profile.user.email, profile_b.user.email])

    def test_once_a_day_and_again_the_next(self, org_a, user_profile):
        _task(org_a, user_profile)
        assert send_due(MORNING) == (1, 0)
        assert send_due(MORNING + timedelta(hours=1)) == (0, 0)
        assert send_due(MORNING + timedelta(days=1)) == (1, 0)
        assert mail.outbox[1].subject == "1 thing is overdue"

    def test_nothing_due_sends_nothing(self, org_a, user_profile):
        _task(org_a, user_profile, due=TODAY + timedelta(days=1))
        _task(org_a, user_profile, due=TODAY - timedelta(days=8))
        _task(org_a, user_profile, status="Completed")
        _task(org_a, user_profile, is_sample=True)
        assert send_due(MORNING) == (0, 0)

    @pytest.mark.parametrize(
        "change",
        [
            {"daily_email": False},
            {"is_active": False},
            {"is_app": True},
            {"created_at": MORNING - timedelta(hours=1)},
        ],
    )
    def test_not_sent_to(self, org_a, user_profile, change):
        _task(org_a, user_profile)
        Profile.objects.filter(pk=user_profile.pk).update(**change)
        assert send_due(MORNING) == (0, 0)

    def test_not_to_a_deactivated_account_or_org(self, org_a, user_profile):
        _task(org_a, user_profile)
        User.objects.filter(pk=user_profile.user_id).update(is_active=False)
        assert send_due(MORNING) == (0, 0)
        User.objects.filter(pk=user_profile.user_id).update(is_active=True)
        Org.objects.filter(pk=org_a.pk).update(is_active=False)
        assert send_due(MORNING) == (0, 0)

    def test_a_module_that_is_off_adds_nothing(self, org_a, user_profile):
        _task(org_a, user_profile)
        with mock.patch.object(daily_email, "module_is_available", return_value=False):
            assert send_due(MORNING) == (0, 0)


class TestContents:
    def test_a_lead_to_follow_up_today(self, org_a, user_profile):
        set_rls_context(org_a.pk)
        lead = Lead.objects.create(
            first_name="Ravi",
            last_name="Shah",
            email="r@example.com",
            org=org_a,
            status="assigned",
            next_follow_up=TODAY,
        )
        lead.assigned_to.add(user_profile)
        assert send_due(MORNING) == (1, 0)
        assert "Follow up with Ravi Shah" in mail.outbox[0].body
        assert f"/leads/{lead.id}" in mail.outbox[0].body

    @pytest.mark.parametrize(
        "change", [{"status": "closed"}, {"next_follow_up": TODAY - timedelta(days=1)}]
    )
    def test_not_a_closed_lead_or_a_past_date(self, org_a, user_profile, change):
        set_rls_context(org_a.pk)
        fields = {"status": "assigned", "next_follow_up": TODAY, **change}
        lead = Lead.objects.create(
            first_name="Ravi", email="r@example.com", org=org_a, **fields
        )
        lead.assigned_to.add(user_profile)
        assert send_due(MORNING) == (0, 0)

    def test_overdue_comes_first_and_is_counted_in_the_subject(
        self, org_a, user_profile
    ):
        _task(org_a, user_profile, title="Today's")
        _task(org_a, user_profile, title="Late", due=TODAY - timedelta(days=7))
        send_due(MORNING)
        message = mail.outbox[0]
        assert message.subject == "1 thing to do today, 1 overdue"
        assert "Late (was due 14 Dec)" in message.body
        assert message.body.index("Late") < message.body.index("Today's")

    def test_lists_ten_and_counts_the_rest(self, org_a, user_profile):
        for n in range(12):
            _task(org_a, user_profile, title=f"Task {n:02}")
        send_due(MORNING)
        assert mail.outbox[0].subject == "12 things to do today"
        assert "Task 09" in mail.outbox[0].body
        assert "Task 10" not in mail.outbox[0].body
        assert "And 2 more." in mail.outbox[0].body

    def test_what_people_typed_stays_text(self, org_a, user_profile):
        _task(org_a, user_profile, title="<b>Tom & Co</b>")
        send_due(MORNING)
        html = mail.outbox[0].alternatives[0].content
        assert "&lt;b&gt;Tom &amp; Co&lt;/b&gt;" in html
        assert "<b>Tom & Co</b>" in mail.outbox[0].body


class TestFailure:
    def test_a_failed_send_is_tried_again_the_same_morning(self, org_a, user_profile):
        _task(org_a, user_profile)
        with mock.patch(
            "common.daily_email.EmailMultiAlternatives.send", side_effect=OSError
        ):
            assert send_due(MORNING) == (0, 1)
        assert send_due(MORNING + timedelta(hours=1)) == (1, 0)

    def test_the_command_says_so(self):
        with mock.patch(
            "common.management.commands.send_daily_emails.send_due",
            side_effect=[(3, 0), (1, 1)],
        ):
            call_command("send_daily_emails")
            with pytest.raises(CommandError):
                call_command("send_daily_emails")


class TestTurningItOff:
    def _link(self, profile):
        return f"/api/public/daily-email/unsubscribe/{unsubscribe_token(profile.id)}/"

    def test_the_link_in_the_email_works_signed_out(
        self, client, org_a, user_profile, admin_profile
    ):
        _task(org_a, user_profile)
        send_due(MORNING)
        header = mail.outbox[0].extra_headers["List-Unsubscribe"]
        assert header == f"<https://api.example.com{self._link(user_profile)}>"

        assert client.get(self._link(user_profile)).status_code == 200
        user_profile.refresh_from_db()
        assert user_profile.daily_email is True, "opening the link changes nothing"

        response = client.post(self._link(user_profile))
        assert b"The morning email is off" in response.content
        user_profile.refresh_from_db()
        admin_profile.refresh_from_db()
        assert (user_profile.daily_email, admin_profile.daily_email) == (False, True)

    def test_a_link_that_was_not_signed_here_is_refused(self, client, user_profile):
        for token in (str(user_profile.id), f"{user_profile.id}:forged", "x"):
            url = f"/api/public/daily-email/unsubscribe/{token}/"
            assert client.post(url).status_code == 404
        user_profile.refresh_from_db()
        assert user_profile.daily_email is True

    def test_the_profile_switch(self, user_client, user_profile, admin_profile):
        assert user_client.get("/api/profile/").json()["user_obj"]["daily_email"]
        response = user_client.patch(
            "/api/profile/", {"daily_email": False}, format="json"
        )
        assert response.json()["user_obj"]["daily_email"] is False
        assert user_client.get("/api/auth/profile/").json()["daily_email"] is False
        admin_profile.refresh_from_db()
        assert admin_profile.daily_email is True


@pytest.mark.postgres_only
@pytest.mark.django_db(transaction=True)
def test_members_from_before_it_existed_are_left_off():
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate([("common", "0075_account_deletion")])
    try:
        old = executor.loader.project_state([("common", "0075_account_deletion")]).apps
        org = old.get_model("common", "Org").objects.create(name="Old")
        user = old.get_model("common", "User").objects.create(email="old@example.com")
        pk = old.get_model("common", "Profile").objects.create(org=org, user=user).pk
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(latest)
    assert Profile.objects.get(pk=pk).daily_email is False
    joined = User.objects.create(email="new@example.com")
    assert Profile.objects.create(org_id=org.pk, user=joined).daily_email is True

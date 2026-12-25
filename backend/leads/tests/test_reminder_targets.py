"""The waiting reminder's options: business hours, a time per lead source, and
passing a lead on to the next member of its web form's rotation."""

from datetime import UTC, datetime, time, timedelta

import pytest
from django.core.management import call_command

from business_hours.models import BusinessCalendar
from common.models import Notification, Profile, User
from common.testing import rls_org, set_modules_off
from leads import alerts, tasks
from leads.models import Lead, LeadSource
from leads.tests.test_waiting_reminder import _reminded, _run
from webforms.models import WebForm

FRIDAY_EVENING = datetime(2026, 12, 4, 18, 0, tzinfo=UTC)
MONDAY = datetime(2026, 12, 7, tzinfo=UTC)
SETTINGS = "/api/org/settings/"


def _member(org, name, active=True):
    user = User.objects.create_user(
        email=f"{name.lower()}@example.com", password="x", name=name
    )
    return Profile.objects.create(user=user, org=org, role="USER", is_active=active)


@pytest.fixture
def org(org_a):
    org_a.lead_response_since = FRIDAY_EVENING - timedelta(days=60)
    org_a.lead_reminder_minutes = 30
    org_a.lead_reminder_since = FRIDAY_EVENING - timedelta(days=60)
    org_a.save()
    return org_a


@pytest.fixture
def at(monkeypatch):
    """Run the reminder as if it were `moment`."""

    def run(moment):
        monkeypatch.setattr(tasks.timezone, "now", lambda: moment)
        _run()
        monkeypatch.undo()

    return run


def _lead(org, arrived, assigned=(), **fields):
    with rls_org(org):
        lead = Lead.objects.create(
            org=org, first_name="Maria", status="assigned", **fields
        )
        Lead.objects.filter(pk=lead.pk).update(created_at=arrived)
        lead.assigned_to.add(*assigned)
    Notification.objects.all().delete()
    return lead


def _open_weekdays(org):
    hours = {}
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday"):
        hours[f"{day}_open"], hours[f"{day}_close"] = time(9), time(17)
    for day in ("saturday", "sunday"):
        hours[f"{day}_open"] = hours[f"{day}_close"] = None
    with rls_org(org):
        BusinessCalendar.objects.update_or_create(
            org=org, is_default=True, defaults={"timezone": "UTC", **hours}
        )


class TestBusinessHours:
    @pytest.fixture(autouse=True)
    def on(self, org):
        _open_weekdays(org)
        org.lead_reminder_business_hours = True
        org.save()

    def test_a_friday_evening_lead_is_due_on_monday_morning(self, org, at):
        asha = _member(org, "Asha")
        lead = _lead(org, FRIDAY_EVENING, [asha])
        at(FRIDAY_EVENING + timedelta(hours=5))
        at(MONDAY + timedelta(hours=9, minutes=29))
        assert _reminded() == []
        at(MONDAY + timedelta(hours=9, minutes=30))
        assert _reminded() == [("Asha", f"/leads/{lead.id}")]
        at(MONDAY + timedelta(hours=9, minutes=31))
        assert len(_reminded()) == 1

    def test_a_late_scheduler_sends_nothing_a_day_after_it_was_due(self, org, at):
        _lead(org, FRIDAY_EVENING, [_member(org, "Asha")])
        at(MONDAY + timedelta(days=1, hours=9, minutes=31))
        assert _reminded() == []

    def test_the_clock_counts_with_tickets_off(self, org, at):
        _lead(org, FRIDAY_EVENING, [_member(org, "Asha")])
        set_modules_off(org, "tickets")
        at(FRIDAY_EVENING + timedelta(minutes=31))
        assert len(_reminded()) == 1

    def test_off_the_clock_counts(self, org, at):
        org.lead_reminder_business_hours = False
        org.save()
        _lead(org, FRIDAY_EVENING, [_member(org, "Asha")])
        at(FRIDAY_EVENING + timedelta(minutes=31))
        assert len(_reminded()) == 1


class TestPerSource:
    def _source(self, org, minutes):
        with rls_org(org):
            LeadSource.objects.create(
                org=org, key="google ads", label="Google ads", reminder_minutes=minutes
            )

    def test_a_source_can_be_quicker_than_the_org(self, org, at):
        self._source(org, 5)
        asha = _member(org, "Asha")
        ad = _lead(org, FRIDAY_EVENING, [asha], source="google ads")
        _lead(org, FRIDAY_EVENING, [asha], source="call")
        at(FRIDAY_EVENING + timedelta(minutes=6))
        assert _reminded() == [("Asha", f"/leads/{ad.id}")]

    def test_a_source_can_be_slower_than_the_org(self, org, at):
        self._source(org, 60)
        _lead(org, FRIDAY_EVENING, [_member(org, "Asha")], source="google ads")
        at(FRIDAY_EVENING + timedelta(minutes=59))
        assert _reminded() == []
        at(FRIDAY_EVENING + timedelta(minutes=60))
        assert len(_reminded()) == 1

    def test_the_org_switch_turns_every_source_off(self, org, at):
        self._source(org, 5)
        org.lead_reminder_minutes = None
        org.save()
        _lead(org, FRIDAY_EVENING, [_member(org, "Asha")], source="google ads")
        at(FRIDAY_EVENING + timedelta(minutes=20))
        assert _reminded() == []


class TestPassingOn:
    @pytest.fixture
    def people(self, org):
        rows = [_member(org, name) for name in ("Asha", "Ben", "Cy")]
        return sorted(rows, key=lambda p: p.id)

    def _form(self, org, people, **values):
        values.setdefault("rotation_pass_on", True)
        values.setdefault("assignment_mode", "rotation")
        with rls_org(org):
            form = WebForm.objects.create(
                org=org, name="Quote", rotation_last_assigned=people[0], **values
            )
            form.rotation_members.set(people)
        return form

    def _holders(self, org, lead):
        with rls_org(org):
            return set(lead.assigned_to.all())

    def _told(self):
        return sorted(Notification.objects.values_list("verb", "recipient__user__name"))

    def test_goes_to_the_next_person_once(self, org, at, people):
        form = self._form(org, people)
        lead = _lead(
            org, FRIDAY_EVENING, people[:1], external_source=f"webform:{form.id}"
        )
        at(FRIDAY_EVENING + timedelta(minutes=31))
        assert self._holders(org, lead) == {people[1]}
        assert self._told() == [(alerts.ASSIGNED, people[1].user.name)]
        at(FRIDAY_EVENING + timedelta(minutes=90))
        assert self._holders(org, lead) == {people[1]}

    @pytest.mark.parametrize(
        "values", [{"rotation_pass_on": False}, {"assignment_mode": "person"}]
    )
    def test_stays_when_the_form_does_not_pass_on(self, org, at, people, values):
        form = self._form(org, people, **values)
        lead = _lead(
            org, FRIDAY_EVENING, people[:1], external_source=f"webform:{form.id}"
        )
        at(FRIDAY_EVENING + timedelta(minutes=31))
        assert self._holders(org, lead) == {people[0]}
        assert self._told() == [(alerts.WAITING, people[0].user.name)]

    def test_stays_with_somebody_put_on_it_by_hand(self, org, at, people):
        form = self._form(org, people)
        boss = _member(org, "Dee")
        lead = _lead(
            org, FRIDAY_EVENING, [people[0], boss], external_source=f"webform:{form.id}"
        )
        at(FRIDAY_EVENING + timedelta(minutes=31))
        assert self._holders(org, lead) == {people[0], boss}

    def test_stays_when_nobody_else_can_take_it(self, org, at, people):
        form = self._form(org, people[:1])
        lead = _lead(
            org, FRIDAY_EVENING, people[:1], external_source=f"webform:{form.id}"
        )
        at(FRIDAY_EVENING + timedelta(minutes=31))
        assert self._holders(org, lead) == {people[0]}
        assert self._told() == [(alerts.WAITING, people[0].user.name)]

    def test_another_orgs_form_is_not_used(self, org, org_b, at, people):
        form = self._form(org_b, [_member(org_b, "Eve")])
        lead = _lead(
            org, FRIDAY_EVENING, people[:1], external_source=f"webform:{form.id}"
        )
        at(FRIDAY_EVENING + timedelta(minutes=31))
        assert self._holders(org, lead) == {people[0]}


class TestSettings:
    def test_an_admin_chooses_business_hours(self, admin_client, user_client, org_a):
        assert (
            admin_client.get(SETTINGS).json()["lead_reminder_business_hours"] is False
        )
        body = {"lead_reminder_business_hours": True}
        assert user_client.patch(SETTINGS, body, format="json").status_code == 403
        assert admin_client.patch(SETTINGS, body, format="json").status_code == 200
        org_a.refresh_from_db()
        assert org_a.lead_reminder_business_hours is True

    def test_an_admin_sets_and_clears_a_sources_time(self, admin_client, user_client):
        row = admin_client.get("/api/leads/sources/").json()["sources"][0]
        assert row["reminder_minutes"] is None
        url = f"/api/leads/sources/{row['id']}/"
        body = {"reminder_minutes": 5}
        assert user_client.patch(url, body, format="json").status_code == 403
        assert (
            admin_client.patch(url, body, format="json").json()["reminder_minutes"] == 5
        )
        renamed = admin_client.patch(url, {"label": "Phoned"}, format="json").json()
        assert renamed["reminder_minutes"] == 5
        bad = admin_client.patch(url, {"reminder_minutes": 7}, format="json")
        assert bad.status_code == 400 and "reminder_minutes" in bad.json()["errors"]
        cleared = admin_client.patch(url, {"reminder_minutes": None}, format="json")
        assert cleared.json()["reminder_minutes"] is None


def test_the_command_reminds(org, capsys):
    call_command("remind_waiting_leads")
    assert "0 lead(s) reminded about" in capsys.readouterr().out

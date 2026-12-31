"""Dashboards made of saved reports, and the line and pie charts (#782).

Run with: pytest common/tests/test_report_dashboards.py -v
"""

import uuid

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from common import report_dashboards
from common.models import PersonalAccessToken, ReportDashboard, SavedReport
from common.testing import set_modules_off, set_rls_context

REPORTS = "/api/reports/"
URL = f"{REPORTS}dashboards/"
pytestmark = pytest.mark.django_db


def one(pk):
    return f"{URL}{pk}/"


@pytest.fixture
def report(org_a, user_profile):
    def make(name="Report", profile=user_profile, **over):
        fields = {"module": "opportunities", "group_by": ["stage"], **over}
        return SavedReport.objects.create(
            org=fields.pop("org", org_a), profile=profile, name=name, **fields
        )

    return make


def save(client, reports_, **over):
    made = client.post(
        URL,
        {"name": "Monday", "reports": [str(r.pk) for r in reports_], **over},
        format="json",
    )
    assert made.status_code == 201, made.data
    return made.data


def names(data):
    return [r["name"] for r in data["reports"]]


# ------------------------------------------------------------------ a dashboard


def test_owner_saves_reads_reorders_and_deletes(user_client, user_profile, report):
    a, b = report("A"), report("B")
    made = save(user_client, [b, a], name="  Monday ")
    assert made["name"] == "Monday"
    assert names(made) == ["B", "A"]
    assert made["is_mine"] and made["can_delete"] and not made["is_shared"]
    assert ReportDashboard.objects.get().profile == user_profile

    changed = user_client.patch(
        one(made["id"]), {"reports": [str(a.pk), str(b.pk)]}, format="json"
    )
    assert changed.status_code == 200, changed.data
    renamed = user_client.patch(one(made["id"]), {"name": "Week"}, format="json")
    assert renamed.data["name"] == "Week"
    assert names(user_client.get(one(made["id"])).data) == ["A", "B"]
    listed = user_client.get(URL).data
    assert [d["id"] for d in listed["dashboards"]] == [made["id"]]
    assert listed["limit"] == report_dashboards.MAX_DASHBOARDS
    assert listed["report_limit"] == report_dashboards.MAX_REPORTS

    assert user_client.delete(one(made["id"])).status_code == 204
    assert SavedReport.objects.count() == 2


@pytest.mark.parametrize(
    "over,field",
    [
        ({"name": " "}, "name"),
        ({"reports": []}, "reports"),
        ({"reports": "abc"}, "reports"),
        ({"reports": ["abc"]}, "reports"),
        ({"reports": [str(uuid.uuid4())]}, "reports"),
        ({"profile": "x"}, "profile"),
        ({"org": "x"}, "org"),
    ],
)
def test_a_bad_dashboard_is_refused(user_client, report, over, field):
    body = {"name": "x", "reports": [str(report().pk)], **over}
    refused = user_client.post(URL, body, format="json")
    assert refused.status_code == 400
    assert field in str(refused.data)
    assert not ReportDashboard.objects.exists()


def test_a_report_goes_on_once_and_only_so_many_fit(user_client, report, monkeypatch):
    monkeypatch.setattr(report_dashboards, "MAX_REPORTS", 2)
    monkeypatch.setattr(report_dashboards, "MAX_DASHBOARDS", 1)
    a, b, c = report("A"), report("B"), report("C")
    for ids in ([a, a], [a, b, c]):
        body = {"name": "x", "reports": [str(r.pk) for r in ids]}
        assert user_client.post(URL, body, format="json").status_code == 400
    save(user_client, [a, b])
    body = {"name": "x", "reports": [str(a.pk)]}
    assert "at most 1" in str(user_client.post(URL, body, format="json").data)


def test_reports_you_cannot_open_cannot_be_put_on_one(
    user_client, report, admin_profile, org_b, profile_b
):
    hidden = report("Hidden", profile=admin_profile)
    elsewhere = report("Theirs", profile=profile_b, org=org_b, is_shared=True)
    for other in (hidden, elsewhere):
        body = {"name": "x", "reports": [str(other.pk)]}
        refused = user_client.post(URL, body, format="json")
        assert refused.status_code == 400
        assert other.name not in str(refused.data)


def test_a_shared_dashboard_takes_only_shared_reports(user_client, report):
    private, shared = report("Mine"), report("Ours", is_shared=True)
    body = {
        "name": "x",
        "is_shared": True,
        "reports": [str(private.pk), str(shared.pk)],
    }
    refused = user_client.post(URL, body, format="json")
    assert refused.status_code == 400
    assert "Mine" in str(refused.data) and "Ours" not in str(refused.data)

    made = save(user_client, [private, shared])
    # Sharing it later is held to the same rule.
    change = {"is_shared": True}
    assert user_client.patch(one(made["id"]), change, format="json").status_code == 400
    private.is_shared = True
    private.save()
    assert user_client.patch(one(made["id"]), change, format="json").status_code == 200


# -------------------------------------------------------------------- who may


def test_a_private_dashboard_is_hidden_from_everyone_else(
    user_client, admin_client, report
):
    made = save(user_client, [report(is_shared=True)])
    assert admin_client.get(URL).data["dashboards"] == []
    for method in ("get", "patch", "delete"):
        answer = getattr(admin_client, method)(one(made["id"]), {}, format="json")
        assert answer.status_code == 404


def test_a_shared_one_is_read_by_the_org_and_changed_by_its_owner(
    user_client, admin_client, org_b_client, report
):
    mine = save(user_client, [report(is_shared=True)], is_shared=True)
    seen = admin_client.get(one(mine["id"])).data
    assert (seen["is_mine"], seen["can_delete"]) == (False, True)
    assert names(seen) == ["Report"]
    refused = admin_client.patch(one(mine["id"]), {"name": "x"}, format="json")
    assert refused.status_code == 403
    assert org_b_client.get(one(mine["id"])).status_code == 404
    assert org_b_client.get(URL).data["dashboards"] == []
    assert admin_client.delete(one(mine["id"])).status_code == 204


def test_a_member_cannot_delete_somebody_elses(
    user_client, admin_client, report, admin_profile
):
    theirs = save(
        admin_client, [report(profile=admin_profile, is_shared=True)], is_shared=True
    )
    assert user_client.get(one(theirs["id"])).data["can_delete"] is False
    assert user_client.delete(one(theirs["id"])).status_code == 403


def test_unauthenticated_is_refused(unauthenticated_client):
    for url in (URL, one(uuid.uuid4())):
        assert unauthenticated_client.get(url).status_code in (401, 403)


def test_a_report_made_private_again_leaves_other_peoples_view(
    user_client, admin_client, report
):
    kept, taken = report("Kept", is_shared=True), report("Taken", is_shared=True)
    made = save(user_client, [taken, kept], is_shared=True)
    taken.is_shared = False
    taken.save()
    seen = admin_client.get(one(made["id"]))
    assert names(seen.data) == ["Kept"]
    assert "Taken" not in str(seen.data) and str(taken.pk) not in str(seen.data)
    assert names(user_client.get(one(made["id"])).data) == ["Taken", "Kept"]


def test_a_deleted_report_leaves_the_dashboard(user_client, report):
    a, b = report("A"), report("B")
    made = save(user_client, [a, b])
    assert user_client.delete(f"{REPORTS}{a.pk}/").status_code == 204
    assert names(user_client.get(one(made["id"])).data) == ["B"]


def test_saving_keeps_a_report_whose_list_is_off(user_client, org_a, report):
    deals, contacts = report("Deals"), report("People", module="contacts")
    contacts.group_by = ["person"]
    contacts.save()
    made = save(user_client, [deals, contacts])
    set_modules_off(org_a, "deals")
    shown = user_client.get(one(made["id"])).data
    assert names(shown) == ["People"]
    # The form can only send back what it was shown.
    saved = user_client.patch(
        one(made["id"]), {"reports": [str(contacts.pk)]}, format="json"
    )
    assert saved.status_code == 200, saved.data
    set_modules_off(org_a)
    assert names(user_client.get(one(made["id"])).data) == ["People", "Deals"]


def test_the_list_does_not_ask_once_per_dashboard(
    user_client, report, django_assert_max_num_queries
):
    a = report("A")
    for n in range(2):
        save(user_client, [a], name=str(n))
    with CaptureQueriesContext(connection) as few:
        user_client.get(URL)
        asked = len(few)
    for n in range(4):
        save(user_client, [a, report(str(n))], name=f"more {n}")
    with django_assert_max_num_queries(asked):
        assert len(user_client.get(URL).data["dashboards"]) == 6


def test_a_token_needs_the_reports_scope(admin_client, admin_profile, report):
    made = save(admin_client, [report(profile=admin_profile)])

    def client(*scopes):
        raw, _token = PersonalAccessToken.generate(
            profile=admin_profile, name="t", scopes=list(scopes)
        )
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
        return c

    assert client("reports:read").get(one(made["id"])).status_code == 200
    assert client("leads:read").get(one(made["id"])).status_code == 403
    assert client("reports:read").delete(one(made["id"])).status_code == 403


def test_the_org_key_reads_shared_dashboards_only(admin_client, admin_profile, report):
    shared = report("S", profile=admin_profile, is_shared=True)
    save(admin_client, [shared])
    public = save(admin_client, [shared], name="Ours", is_shared=True)
    key = APIClient()
    key.credentials(HTTP_TOKEN=admin_profile.org.api_key)
    listed = key.get(URL)
    assert listed.status_code == 200, listed.data
    assert [d["id"] for d in listed.data["dashboards"]] == [public["id"]]


# --------------------------------------------------------------- people leaving


def test_a_person_leaving_takes_only_their_private_ones(
    user_client, admin_client, user_profile, report
):
    shared = report(is_shared=True)
    save(user_client, [shared])
    kept = save(user_client, [shared], name="Ours", is_shared=True)
    assert admin_client.delete(f"/api/user/{user_profile.user_id}/").status_code == 200
    left = admin_client.get(URL).data["dashboards"]
    assert [(d["id"], d["owner_name"]) for d in left] == [(kept["id"], "")]
    assert ReportDashboard.objects.count() == 1


def test_a_deleted_account_takes_only_its_private_ones(
    user_client, regular_user, report
):
    from common.account_deletion import _forget_person

    shared = report(is_shared=True)
    save(user_client, [shared])
    kept = save(user_client, [shared], name="Ours", is_shared=True)
    _forget_person(regular_user)
    assert [str(d.pk) for d in ReportDashboard.objects.all()] == [kept["id"]]


@pytest.mark.postgres_only
def test_the_database_keeps_orgs_apart(org_a, org_b, admin_profile, profile_b):
    for org, profile in ((org_a, admin_profile), (org_b, profile_b)):
        set_rls_context(org)
        ReportDashboard.objects.create(
            org=org, profile=profile, name=org.name, is_shared=True
        )
    set_rls_context(org_a)
    assert [d.org_id for d in ReportDashboard.objects.all()] == [org_a.id]


# --------------------------------------------------------------- line and pie


def ask(client, **over):
    body = {"module": "opportunities", "group_by": ["created_month"], **over}
    return client.post(f"{REPORTS}preview/", body, format="json")


@pytest.mark.parametrize(
    "over",
    [
        {"display": "line"},
        {"display": "line", "group_by": ["closed_month", "person"]},
        {"display": "line", "measure": "average", "amount_field": "amount"},
        {"display": "pie", "group_by": ["stage"]},
        {
            "display": "pie",
            "group_by": ["stage"],
            "measure": "sum",
            "amount_field": "amount",
        },
    ],
)
def test_line_and_pie_charts_are_taken(user_client, over):
    assert ask(user_client, **over).status_code == 200


@pytest.mark.parametrize(
    "over,field",
    [
        ({"display": "line", "group_by": ["stage"]}, "group_by"),
        ({"display": "line", "group_by": ["stage", "created_month"]}, "group_by"),
        ({"display": "line", "group_by": []}, "group_by"),
        ({"display": "pie", "group_by": ["stage", "person"]}, "group_by"),
        ({"display": "pie", "group_by": []}, "group_by"),
        (
            {
                "display": "pie",
                "group_by": ["stage"],
                "measure": "average",
                "amount_field": "amount",
            },
            "measure",
        ),
    ],
)
def test_a_chart_that_cannot_be_drawn_is_refused(user_client, over, field):
    refused = ask(user_client, **over)
    assert refused.status_code == 400
    assert field in str(refused.data)


def test_a_change_of_chart_is_checked_against_the_stored_groups(user_client, report):
    made = report()
    url = f"{REPORTS}{made.pk}/"
    refused = user_client.patch(url, {"display": "line"}, format="json")
    assert refused.status_code == 400
    assert user_client.patch(url, {"display": "pie"}, format="json").status_code == 200


def test_every_list_offers_a_month_to_draw_a_line_by(user_client):
    for source in user_client.get(f"{REPORTS}options/").data["lists"]:
        months = [g["key"] for g in source["group_by"] if g["month"]]
        assert months and all(key.endswith("_month") for key in months)

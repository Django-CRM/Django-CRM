"""Custom reports (#782): each viewer's own records, each counted once.

Run with: pytest common/tests/test_reports.py -v
"""

import csv
import io
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.db import connection

from accounts.models import Account
from cases.models import Case
from common import reports
from common.models import (
    PersonalAccessToken,
    Profile,
    SavedReport,
    Tags,
    User,
)
from common.testing import (
    _make_authenticated_client,
    set_modules_off,
    set_rls_context,
)
from contacts.models import Contact
from invoices.models import Invoice
from leads.models import Lead
from opportunity.models import DealPipeline, DealStage, Opportunity

URL = "/api/reports/"
PREVIEW = f"{URL}preview/"
pytestmark = pytest.mark.django_db


def one(pk, tail=""):
    return f"{URL}{pk}/{tail}"


def body(**over):
    return {
        "name": "Deals by person",
        "module": "opportunities",
        "group_by": ["person"],
        **over,
    }


def save(client, **over):
    made = client.post(URL, body(**over), format="json")
    assert made.status_code == 201, made.data
    return made.data


def preview(client, **over):
    ran = client.post(PREVIEW, body(**over), format="json")
    assert ran.status_code == 200, ran.data
    return ran.data


def table(result):
    """``{(group labels..., currency): value}``."""
    return {
        (*[g["label"] for g in row["groups"]], row["currency"]): row["value"]
        for row in result["rows"]
    }


@pytest.fixture
def colleague(org_a):
    user = User.objects.create_user(email="colleague@test.com", password="x")
    profile = Profile.objects.create(user=user, org=org_a, role="USER", is_active=True)
    return SimpleNamespace(
        user=user,
        profile=profile,
        client=_make_authenticated_client(user, org_a, profile),
    )


@pytest.fixture
def deal(org_a):
    def make(name="Deal", people=(), tags=(), **fields):
        fields.setdefault("currency", "USD")
        record = Opportunity.objects.create(org=org_a, name=name, **fields)
        record.assigned_to.set(people)
        record.tags.set(tags)
        return record

    return make


# ---------------------------------------------------------------- saving one


def test_owner_saves_reads_changes_and_deletes(user_client, user_profile):
    made = save(user_client, name="  By stage ", group_by=["stage"])
    assert made["name"] == "By stage"
    assert (made["measure"], made["amount_field"], made["display"]) == (
        "count",
        "",
        "table",
    )
    assert made["is_mine"] and made["can_delete"] and not made["is_shared"]
    assert SavedReport.objects.get().profile == user_profile

    changed = user_client.patch(
        one(made["id"]),
        {"measure": "sum", "amount_field": "amount", "is_shared": True},
        format="json",
    )
    assert changed.status_code == 200, changed.data
    assert changed.data["group_by"] == ["stage"]
    assert user_client.get(one(made["id"])).data["measure"] == "sum"
    listed = user_client.get(URL).data
    assert [r["id"] for r in listed["reports"]] == [made["id"]]
    assert listed["limit"] == reports.MAX_REPORTS

    assert user_client.delete(one(made["id"])).status_code == 204
    assert not SavedReport.objects.exists()


@pytest.mark.parametrize(
    "over,field",
    [
        ({"name": "  "}, "name"),
        ({"module": "tasks"}, "module"),
        ({"group_by": ["salary"]}, "group_by"),
        ({"group_by": []}, "group_by"),
        ({"group_by": ["person", "person"]}, "group_by"),
        ({"group_by": ["person", "tag", "stage"]}, "group_by"),
        ({"group_by": "person"}, "group_by"),
        ({"group_by": [{"a": 1}]}, "group_by"),
        ({"display": "number"}, "group_by"),
        ({"display": "radar"}, "display"),
        ({"measure": "max"}, "measure"),
        ({"measure": "sum"}, "amount_field"),
        ({"measure": "sum", "amount_field": "org__api_key"}, "amount_field"),
        ({"amount_field": "amount"}, "amount_field"),
        (
            {"module": "cases", "measure": "sum", "amount_field": "amount"},
            "measure",
        ),
        ({"filters": {"limit": ["1"]}}, "filters"),
        ({"filters": {"assigned_to": ["x"]}}, "filters"),
        ({"filters": []}, "filters"),
        ({"org": str(uuid.uuid4())}, "org"),
        ({"profile": str(uuid.uuid4())}, "profile"),
    ],
)
def test_a_report_that_cannot_run_is_refused(user_client, over, field):
    refused = user_client.post(URL, body(**over), format="json")
    assert refused.status_code == 400
    assert field in refused.data
    if field != "name":
        assert user_client.post(PREVIEW, body(**over), format="json").status_code == 400
    assert not SavedReport.objects.exists()


def test_a_change_is_checked_against_what_is_stored(user_client):
    made = save(user_client)
    for change, field in (
        ({"module": "leads"}, "module"),
        ({"display": "number"}, "group_by"),
        ({"measure": "sum"}, "amount_field"),
        ({"filters": {"closed_on__gte": ["soon"]}}, "filters"),
    ):
        refused = user_client.patch(one(made["id"]), change, format="json")
        assert refused.status_code == 400
        assert field in refused.data


def test_a_person_can_keep_only_so_many(user_client, admin_client, monkeypatch):
    monkeypatch.setattr(reports, "MAX_REPORTS", 1)
    made = save(user_client)
    assert user_client.post(URL, body(), format="json").status_code == 400
    renamed = user_client.patch(one(made["id"]), {"name": "New"}, format="json")
    assert renamed.status_code == 200
    save(admin_client)


# ---------------------------------------------------------------- who may


def test_a_private_report_is_hidden_from_everyone_else(
    user_client, admin_client, org_b_client, colleague
):
    made = save(user_client)
    for client in (admin_client, colleague.client, org_b_client):
        assert client.get(URL).data["reports"] == []
        for tail in ("", "data/", "export/"):
            assert client.get(one(made["id"], tail)).status_code == 404
        assert client.patch(one(made["id"]), {}, format="json").status_code == 404
        assert client.delete(one(made["id"])).status_code == 404
    assert SavedReport.objects.count() == 1


def test_a_shared_report_is_read_by_the_org_and_changed_by_its_owner(
    user_client, admin_client, org_b_client, colleague
):
    made = save(user_client, is_shared=True)
    seen = colleague.client.get(one(made["id"]))
    assert seen.status_code == 200
    assert (seen.data["is_mine"], seen.data["can_delete"]) == (False, False)
    assert len(colleague.client.get(URL).data["reports"]) == 1
    change = {"name": "Mine now"}
    for client in (colleague.client, admin_client):
        refused = client.patch(one(made["id"]), change, format="json")
        assert refused.status_code == 403
    assert colleague.client.delete(one(made["id"])).status_code == 403

    assert org_b_client.get(URL).data["reports"] == []
    assert org_b_client.get(one(made["id"], "data/")).status_code == 404
    assert org_b_client.delete(one(made["id"])).status_code == 404

    assert admin_client.get(one(made["id"])).data["can_delete"] is True
    assert admin_client.delete(one(made["id"])).status_code == 204


def test_unauthenticated_is_refused(unauthenticated_client):
    for url in (URL, f"{URL}options/", one(uuid.uuid4(), "data/")):
        assert unauthenticated_client.get(url).status_code in (401, 403)
    assert unauthenticated_client.post(PREVIEW, body()).status_code in (401, 403)


def test_a_shared_report_counts_what_its_viewer_may_open(
    user_client, admin_client, colleague, user_profile, deal
):
    deal("Mine", [user_profile], amount=100)
    deal("Theirs", [colleague.profile], amount=1000)
    made = save(admin_client, is_shared=True, measure="sum", amount_field="amount")

    def total(client):
        return client.get(one(made["id"], "data/")).data["totals"]

    assert total(admin_client) == [{"currency": "USD", "count": 2, "value": "1100.00"}]
    assert total(user_client) == [{"currency": "USD", "count": 1, "value": "100.00"}]
    assert total(colleague.client)[0]["value"] == "1000.00"
    text = b"".join(
        user_client.get(one(made["id"], "export/")).streaming_content
    ).decode()
    assert "1000" not in text and "100.00" in text


def test_another_orgs_records_are_never_counted(admin_client, org_b, deal):
    deal("Ours")
    Opportunity.objects.create(org=org_b, name="Not ours", currency="USD")
    assert preview(admin_client)["totals"][0]["count"] == 1


# ---------------------------------------------------------------- the figures


def test_two_assignees_and_a_joining_filter_do_not_repeat_an_amount(
    admin_client, user_profile, admin_profile, org_a, deal
):
    tags = [Tags.objects.create(name=n, org=org_a) for n in ("Hot", "Big")]
    people = [user_profile, admin_profile]
    deal("Shared", people, tags, amount=100)
    deal("Alone", [user_profile], amount=50)
    ids = [str(p.id) for p in people]
    result = preview(
        admin_client,
        measure="sum",
        amount_field="amount",
        filters={"assigned_to": ids},
    )
    assert sorted(table(result).values()) == ["100.00", "150.00"]
    assert result["totals"] == [{"currency": "USD", "count": 2, "value": "150.00"}]
    assert result["overlapping"] is True

    both = preview(
        admin_client,
        measure="sum",
        amount_field="amount",
        group_by=["person", "tag"],
        filters={"tags": [str(t.id) for t in tags]},
    )
    assert set(table(both).values()) == {"100.00"} and len(both["rows"]) == 4
    assert both["totals"][0]["value"] == "100.00"
    by_stage = preview(
        admin_client,
        measure="sum",
        amount_field="amount",
        group_by=["stage"],
        filters={"assigned_to": ids},
    )
    assert by_stage["overlapping"] is False
    assert list(table(by_stage).values()) == ["150.00"]


def test_currencies_are_kept_apart(admin_client, org_a, deal):
    org_a.default_currency = "EUR"
    org_a.save()
    deal(amount=10, currency="USD")
    deal(amount=20, currency="INR")
    deal(amount=5, currency=None)
    deal(amount=None)
    result = preview(
        admin_client, measure="sum", amount_field="amount", group_by=["person"]
    )
    assert table(result) == {
        ("Nobody", "EUR"): "5.00",
        ("Nobody", "INR"): "20.00",
        ("Nobody", "USD"): "10.00",
    }
    assert [t["currency"] for t in result["totals"]] == ["EUR", "INR", "USD"]
    assert result["without_amount"] == 1
    # A count has no currency, and takes the deal with no amount.
    counted = preview(admin_client)
    assert counted["totals"] == [{"currency": None, "count": 4, "value": "4"}]
    assert counted["without_amount"] == 0


def test_an_average_is_over_the_records_that_have_an_amount(admin_client, deal):
    deal(amount=10)
    deal(amount=Decimal("15.01"))
    deal(amount=None)
    result = preview(
        admin_client,
        measure="average",
        amount_field="amount",
        display="number",
        group_by=[],
    )
    assert result["rows"][0]["value"] in ("12.50", "12.51")
    assert result["rows"][0]["groups"] == []
    assert result["measure_label"] == "Average: Amount"


@pytest.mark.parametrize("measure,value", [("sum", "0.00"), ("average", None)])
def test_nothing_to_add_up(admin_client, measure, value):
    result = preview(
        admin_client,
        measure=measure,
        amount_field="amount",
        display="number",
        group_by=[],
    )
    assert result["totals"] == [{"currency": "USD", "count": 0, "value": value}]
    assert preview(admin_client)["rows"] == []


def test_months_follow_the_orgs_day(admin_client, org_a, deal):
    org_a.timezone = "Asia/Kolkata"
    org_a.save()
    late, early = deal("Late"), deal("Early")
    # 23:30 UTC on 31 October is already November in Kolkata.
    Opportunity.objects.filter(pk=late.pk).update(
        created_at=datetime(2026, 10, 31, 23, 30, tzinfo=UTC)
    )
    Opportunity.objects.filter(pk=early.pk).update(
        created_at=datetime(2026, 10, 31, 12, tzinfo=UTC)
    )
    rows = preview(admin_client, group_by=["created_month"])["rows"]
    assert [r["groups"][0] for r in rows] == [
        {"value": "2026-10", "label": "Oct 2026"},
        {"value": "2026-11", "label": "Nov 2026"},
    ]


def test_a_date_column_keeps_its_own_month(admin_client, org_a, deal):
    org_a.timezone = "Pacific/Honolulu"
    org_a.save()
    deal(closed_on=date(2026, 11, 1))
    deal()
    rows = preview(admin_client, group_by=["closed_month"])["rows"]
    assert [r["groups"][0]["label"] for r in rows] == ["Nov 2026", "No date"]


def test_a_stage_two_pipelines_share_is_two_groups(admin_client, org_a, deal):
    deal()
    first = Opportunity.objects.get()
    stage = DealStage.objects.get(pipeline=first.pipeline, code=first.stage)
    other = DealPipeline.objects.create(org=org_a, name="Renewals")
    DealStage.objects.create(
        org=org_a, pipeline=other, code=stage.code, label="Asked", order=0
    )
    deal(pipeline=other, stage=stage.code)
    labels = [k[0] for k in table(preview(admin_client, group_by=["stage"]))]
    assert labels == [f"{first.pipeline.name}: {stage.label}", "Renewals: Asked"]


def test_groups_come_in_a_useful_order(admin_client, org_a, user_profile, deal):
    for priority in ("Low", "Urgent", "Low"):
        Case.objects.create(org=org_a, name="T", status="New", priority=priority)
    result = preview(admin_client, module="cases", group_by=["priority"])
    order = [str(label) for _value, label in Case._meta.get_field("priority").choices]
    labels = [k[0] for k in table(result)]
    assert labels == [label for label in order if label in labels]
    assert len(labels) == 2

    deal("a", [user_profile], amount=5)
    deal("b", amount=1)
    deal("c", amount=1)
    ranked = preview(admin_client, measure="sum", amount_field="amount")
    # Unassigned is last even when it is bigger.
    assert [r["groups"][0]["value"] is None for r in ranked["rows"]] == [False, True]


def test_two_people_with_one_name_are_told_apart(
    admin_client, user_profile, colleague, deal
):
    User.objects.filter(pk__in=[user_profile.user_id, colleague.user.pk]).update(
        name="Asha"
    )
    deal("a", [user_profile])
    deal("b", [colleague.profile])
    assert {k[0] for k in table(preview(admin_client))} == {
        f"Asha ({user_profile.user.email})",
        "Asha (colleague@test.com)",
    }


def test_too_many_groups_are_cut_and_said_so(admin_client, monkeypatch, deal):
    monkeypatch.setattr(reports, "MAX_ROWS", 2)
    for month in (1, 2, 3):
        deal(closed_on=date(2026, month, 1))
    made = save(admin_client, group_by=["closed_month"])
    result = admin_client.get(one(made["id"], "data/")).data
    assert [r["groups"][0]["value"] for r in result["rows"]] == ["2026-02", "2026-03"]
    assert result["truncated"] is True
    assert result["totals"][0]["count"] == 3
    exported = admin_client.get(one(made["id"], "export/"))
    assert len(b"".join(exported.streaming_content).splitlines()) == 4


def test_a_leads_report_holds_what_the_leads_list_holds(admin_client, org_a):
    for status, sample in (("assigned", True), ("closed", False), ("converted", False)):
        Lead.objects.create(
            org=org_a, first_name=status, status=status, is_sample=sample
        )
    result = preview(admin_client, module="leads", group_by=["status"])
    assert {r["groups"][0]["value"] for r in result["rows"]} == {"assigned", "closed"}


def test_a_leads_report_can_include_converted_leads(admin_client, org_a):
    for status in ("assigned", "converted"):
        Lead.objects.create(org=org_a, first_name=status, status=status)

    def counted(**filters):
        rows = preview(
            admin_client, module="leads", group_by=["status"], filters=filters
        )["rows"]
        return {r["groups"][0]["value"] for r in rows}

    assert counted(converted=["true"]) == {"assigned", "converted"}
    assert counted(converted=["false"]) == {"assigned"}
    assert counted(converted=["true"], status=["converted"]) == {"converted"}


def test_only_a_report_can_ask_for_converted_leads(admin_client, org_a):
    Lead.objects.create(org=org_a, first_name="Won", status="converted")
    listed = admin_client.get("/api/leads/", {"converted": "true"})
    assert "Won" not in str(listed.data)
    view = {"module": "leads", "name": "V", "filters": {"converted": ["true"]}}
    refused = admin_client.post("/api/saved-views/", view, format="json")
    assert refused.status_code == 400


def test_every_list_can_use_every_choice_it_offers(admin_client, org_a, admin_profile):
    account = Account.objects.create(
        org=org_a, name="Acme", annual_revenue=5, currency="USD"
    )
    records = [
        account,
        Lead.objects.create(org=org_a, first_name="L", opportunity_amount=5),
        Contact.objects.create(org=org_a, first_name="C", account=account),
        Opportunity.objects.create(org=org_a, name="D", amount=5, account=account),
        Case.objects.create(org=org_a, name="T", status="New", priority="Low"),
        Invoice.objects.create(org=org_a, invoice_title="I", account=account),
    ]
    for record in records:
        record.assigned_to.add(admin_profile)
    lists = admin_client.get(f"{URL}options/").data["lists"]
    assert [entry["module"] for entry in lists] == list(reports.REPORT_LISTS)
    for entry in lists:
        for field in entry["group_by"]:
            result = preview(
                admin_client, module=entry["module"], group_by=[field["key"]]
            )
            assert result["overlapping"] == field["overlapping"]
            assert [r["count"] for r in result["rows"]] == [1], (entry, field)
        for amount in entry["amounts"]:
            result = preview(
                admin_client,
                module=entry["module"],
                measure="sum",
                amount_field=amount["key"],
            )
            assert result["totals"][0]["count"] == 1


# ---------------------------------------------------------------- modules, tokens


def test_a_report_on_an_off_module_is_hidden_and_comes_back(admin_client, org_a):
    made = save(admin_client)
    set_modules_off(org_a, "deals")
    assert admin_client.get(URL).data["reports"] == []
    for tail in ("", "data/", "export/"):
        assert admin_client.get(one(made["id"], tail)).status_code == 404
    refused = admin_client.post(PREVIEW, body(), format="json")
    assert refused.status_code == 400 and "switched off" in str(refused.data)
    offered = admin_client.get(f"{URL}options/").data["lists"]
    assert "opportunities" not in [entry["module"] for entry in offered]
    set_modules_off(org_a)
    assert admin_client.get(one(made["id"])).status_code == 200


def token_client(profile, *scopes):
    from rest_framework.test import APIClient

    raw, _token = PersonalAccessToken.generate(
        profile=profile, name="t", scopes=list(scopes)
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


def test_a_token_needs_the_lists_own_scope_too(admin_client, admin_profile):
    made = save(admin_client)
    half = token_client(admin_profile, "reports:read", "leads:read")
    assert half.get(one(made["id"])).status_code == 200
    for refused in (
        half.get(one(made["id"], "data/")),
        half.get(one(made["id"], "export/")),
        half.post(PREVIEW, body(), format="json"),
    ):
        assert refused.status_code == 403
        assert "opportunities:read" in str(refused.data)
    # A preview writes nothing, so `read` is enough for it, and only for it.
    assert half.post(URL, body(), format="json").status_code == 403
    whole = token_client(admin_profile, "reports:read", "opportunities:read")
    assert whole.get(one(made["id"], "data/")).status_code == 200
    assert whole.post(PREVIEW, body(), format="json").status_code == 200
    none = token_client(admin_profile, "opportunities:read")
    assert none.get(one(made["id"], "data/")).status_code == 403


def test_the_org_key_reads_shared_reports_only(admin_client, org_a):
    from rest_framework.test import APIClient

    private = save(admin_client)
    shared = save(admin_client, name="Shared", is_shared=True)
    client = APIClient()
    client.credentials(HTTP_TOKEN=org_a.api_key)
    assert [r["id"] for r in client.get(URL).data["reports"]] == [shared["id"]]
    assert client.get(one(private["id"], "data/")).status_code == 404
    assert client.get(one(shared["id"], "data/")).status_code == 200


# ---------------------------------------------------------------- the file


def test_the_csv_holds_the_same_figures(admin_client, org_a, deal):
    account = Account.objects.create(org=org_a, name="=HYPERLINK(1)")
    deal(amount=5, account=account)
    made = save(
        admin_client, group_by=["account"], measure="sum", amount_field="amount"
    )
    response = admin_client.get(one(made["id"], "export/"))
    assert response.status_code == 200
    assert "report-opportunities-" in response["Content-Disposition"]
    text = b"".join(response.streaming_content).decode("utf-8-sig")
    assert list(csv.reader(io.StringIO(text))) == [
        ["Account", "Currency", "Total: Amount", "Records"],
        ["'=HYPERLINK(1)", "USD", "5.00", "1"],
    ]
    counted = save(admin_client, name="n", display="number", group_by=[])
    text = b"".join(
        admin_client.get(one(counted["id"], "export/")).streaming_content
    ).decode("utf-8-sig")
    assert text.split() == ["Records", "1"]


# ---------------------------------------------------------------- the database


@pytest.mark.skipif(connection.vendor != "postgresql", reason="Uses INTERVAL")
def test_late_tickets_can_be_counted(admin_client, org_a):
    late = Case.objects.create(
        org=org_a,
        name="Late",
        status="New",
        priority="Low",
        sla_first_response_hours=1,
    )
    Case.objects.filter(pk=late.pk).update(created_at=datetime(2026, 1, 1, tzinfo=UTC))
    result = preview(
        admin_client,
        module="cases",
        group_by=["status", "person"],
        filters={"sla_breached": ["true"], "status": ["New", "Assigned"]},
    )
    assert result["totals"][0]["count"] == 1


@pytest.mark.postgres_only
def test_the_database_keeps_orgs_apart(org_a, org_b, admin_profile, profile_b):
    for org, profile in ((org_a, admin_profile), (org_b, profile_b)):
        set_rls_context(org)
        SavedReport.objects.create(
            org=org, profile=profile, module="leads", name=org.name, is_shared=True
        )
    set_rls_context(org_a)
    assert [r.org_id for r in SavedReport.objects.all()] == [org_a.id]


def test_a_deleted_person_leaves_their_shared_reports(
    user_client, colleague, regular_user
):
    from common.account_deletion import _forget_person

    save(user_client)
    shared = save(user_client, name="Team", is_shared=True)
    _forget_person(regular_user)
    assert [str(r.pk) for r in SavedReport.objects.all()] == [shared["id"]]
    left = colleague.client.get(one(shared["id"])).data
    assert regular_user.email not in str(left["owner_name"])
    assert colleague.client.get(one(shared["id"], "data/")).status_code == 200


def test_a_removed_member_leaves_their_shared_reports(
    user_client, admin_client, user_profile
):
    save(user_client)
    shared = save(user_client, name="Team", is_shared=True)
    assert admin_client.delete(f"/api/user/{user_profile.user_id}/").status_code == 200
    left = admin_client.get(one(shared["id"])).data
    assert (left["owner_name"], left["is_mine"], left["can_delete"]) == (
        "",
        False,
        True,
    )
    assert SavedReport.objects.count() == 1
    refused = admin_client.patch(one(shared["id"]), {"name": "x"}, format="json")
    assert refused.status_code == 403

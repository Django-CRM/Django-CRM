"""Ad spend: read from Google's and Meta's reports, and set beside what each
campaign brought."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from common.rls import ORG_SCOPED_TABLES
from leads.campaigns import MAX_ROWS
from leads.models import AdSpend, Lead

pytestmark = pytest.mark.django_db

URL = "/api/leads/ad-spend/"
OUTCOMES = "/api/leads/outcomes/"


@pytest.fixture(autouse=True)
def _fresh_throttles():
    cache.clear()
    yield
    cache.clear()


def _today(days=0):
    return (timezone.localdate() - timedelta(days=days)).isoformat()


def _send(client, text, name="report.csv"):
    file = SimpleUploadedFile(name, text.encode())
    return client.post(URL, {"file": file}, format="multipart")


def _refused(client, text):
    response = _send(client, text)
    assert response.status_code == 400, response.content
    assert not AdSpend.objects.exists()
    return str(response.json())


def _stored():
    rows = AdSpend.objects.order_by("day", "campaign")
    return [(r.campaign, r.day.isoformat(), r.amount, r.currency) for r in rows]


def _lead(org, campaign, **fields):
    return Lead.objects.create(
        org=org, first_name="A", campaign_tags={"utm_campaign": campaign}, **fields
    )


def test_googles_report(admin_client):
    response = _send(
        admin_client,
        "Campaign report\n"
        '"December 1, 2026 - December 2, 2026"\n'
        "Day,Campaign,Currency code,Cost,Clicks\n"
        '2026-12-01,Spring sale,USD,"1,234.50",10\n'
        "2026-12-02,Spring sale,USD,10,1\n"
        ',Total: Account,USD,"1,244.50",11\n',
    )
    assert response.status_code == 200, response.content
    assert response.json()["loaded"] == 2
    assert _stored() == [
        ("Spring sale", "2026-12-01", Decimal("1234.50"), "USD"),
        ("Spring sale", "2026-12-02", Decimal("10"), "USD"),
    ]


def test_metas_report_adds_up_a_campaigns_ad_sets(admin_client):
    response = _send(
        admin_client,
        "Campaign name,Ad set name,Day,Amount spent (USD),Reporting starts,"
        "Reporting ends\n"
        "Spring,One,2026-12-01,5.25,2026-12-01,2026-12-01\n"
        "Spring,Two,2026-12-01,4.75,2026-12-01,2026-12-01\n",
    )
    assert response.status_code == 200, response.content
    assert _stored() == [("Spring", "2026-12-01", Decimal("10"), "USD")]


def test_loading_a_day_again_replaces_it(admin_client):
    _send(admin_client, "campaign,day,cost\nA,2026-12-01,5\nA,2026-12-02,6\n")
    _send(admin_client, "campaign,day,cost\nA,2026-12-02,7\nA,2026-12-03,8\n")
    assert [row[2] for row in _stored()] == [5, 7, 8]


@pytest.mark.parametrize(
    ("rows", "says"),
    [
        ("campaign,cost\nA,1\n", "a column"),
        ("campaign,day,cost\n", "no rows"),
        ("campaign,day,cost\nA,2026-12-01,1\nA,03/04/2026,1\n", "Row 2: write the day"),
        ("campaign,day,cost\nA,2026-12-01,ten\n", "Row 1: write the amount"),
        ('campaign,day,cost\nA,2026-12-01,"1.234,50"\n', "write the amount"),
        ("campaign,day,cost\nA,2026-12-01,-5\n", "out of range"),
        ("campaign,day,cost\nA,2026-12-01,99999999999\n", "out of range"),
        (f"campaign,day,cost\n{'a' * 501},2026-12-01,1\n", "too long"),
        ("campaign,day,cost,currency\nA,2026-12-01,1,EUR\n", "not in USD"),
        ("campaign,day,amount spent (EUR)\nA,2026-12-01,1\n", "not in USD"),
        (
            "campaign name,reporting starts,reporting ends,amount spent (USD)\n"
            "A,2026-12-01,2026-12-31,1\n",
            "by day",
        ),
    ],
)
def test_a_wrong_file_loads_nothing_and_says_why(admin_client, rows, says):
    assert says in _refused(admin_client, rows)


def test_no_file_and_the_wrong_kind(admin_client):
    assert admin_client.post(URL, {}, format="multipart").status_code == 400
    assert _send(admin_client, "x", name="report.pdf").status_code == 400


def test_the_cost_of_a_lead_and_of_a_win(admin_client, user_client, org_a, org_b):
    now = timezone.now()
    _lead(org_a, "Spring", won_at=now)
    for _ in range(3):
        _lead(org_a, "Spring")
    _lead(org_a, "Free")
    _send(
        admin_client,
        f"campaign,day,cost\nSpring,{_today()},60\nSpring,{_today(1)},40\n"
        f"Spring,{_today(400)},999\nNobody,{_today()},7\n",
    )
    AdSpend.objects.create(
        org=org_b, campaign="Spring", day=_today(), currency="USD", amount=500
    )
    # From before the organization changed its currency.
    AdSpend.objects.create(
        org=org_a, campaign="Spring", day=_today(), currency="EUR", amount=500
    )
    body = admin_client.get(OUTCOMES).json()
    assert body["currency"] == "USD"
    costs = [
        (
            c["campaign"],
            c["new_leads"],
            c["spend"],
            c["cost_per_lead"],
            c["cost_per_win"],
        )
        for c in body["campaigns"]
    ]
    assert costs == [
        ("Spring", 4, "100.00", "25.00", "100.00"),
        ("Free", 1, None, None, None),
        ("Nobody", 0, "7.00", None, None),
    ]
    assert user_client.get(OUTCOMES).json()["campaigns"] is None


def test_paid_campaigns_are_capped_too(admin_client):
    rows = "".join(f"c{n},{_today()},1\n" for n in range(MAX_ROWS + 5))
    _send(admin_client, "campaign,day,cost\n" + rows)
    assert len(admin_client.get(OUTCOMES).json()["campaigns"]) == MAX_ROWS


def test_an_admin_can_remove_it_all(admin_client, org_a, org_b):
    for org in (org_a, org_b):
        AdSpend.objects.create(
            org=org, campaign="A", day=_today(), currency="USD", amount=1
        )
    assert admin_client.delete(URL).status_code == 204
    assert [row.org for row in AdSpend.objects.all()] == [org_b]


def test_only_an_admin_may_change_it(
    user_client, unauthenticated_client, admin_client, admin_profile, org_a
):
    row = AdSpend.objects.create(
        org=org_a, campaign="A", day=_today(), currency="USD", amount=1
    )
    text = f"campaign,day,cost\nA,{_today()},9\n"
    assert _send(user_client, text).status_code == 403
    assert user_client.delete(URL).status_code == 403
    assert _send(unauthenticated_client, text).status_code in (401, 403)
    type(admin_profile).all_objects.filter(pk=admin_profile.pk).update(is_app=True)
    assert _send(admin_client, text).status_code in (401, 403)
    row.refresh_from_db()
    assert row.amount == 1


def test_the_table_is_under_row_level_security():
    assert "ad_spend" in ORG_SCOPED_TABLES

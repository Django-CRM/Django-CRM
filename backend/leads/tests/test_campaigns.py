"""Campaign tags: read from a form or a webhook, kept, copied and counted."""

import pytest
from django.core.cache import cache
from django.utils import timezone

from contacts.models import Contact
from leads.campaigns import MAX_LENGTH, MAX_ROWS, read_tags
from leads.models import Lead, LeadIntake
from opportunity.models import Opportunity
from webforms.models import WebForm, WebFormField

pytestmark = pytest.mark.django_db

SPRING = {"utm_source": "google", "utm_campaign": "Spring sale", "gclid": "Cj0"}
OUTCOMES = "/api/leads/outcomes/"


@pytest.fixture(autouse=True)
def _fresh_throttles():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def form(org_a):
    form = WebForm.objects.create(name="Contact", org=org_a, is_published=True)
    WebFormField.objects.create(
        form=form,
        org=org_a,
        source=WebFormField.SOURCE_LEAD,
        lead_field="email",
        label="Email",
    )
    return form


@pytest.fixture
def submit(unauthenticated_client, form):
    def send(**body):
        response = unauthenticated_client.post(
            f"/api/public/forms/{form.org_id}/{form.id}/submit/", body, format="json"
        )
        assert response.status_code == 200, response.content

    return send


def test_only_known_tags_are_kept_as_short_plain_text():
    assert read_tags(
        {
            "utm_source": "  google ",
            "utm_medium": "",
            "utm_campaign": "a\x00b",
            "utm_term": ["x"],
            "utm_content": {"$": 1},
            "fbclid": "f" * 900,
            "utm_other": "no",
            "status": "converted",
        }
    ) == {"utm_source": "google", "utm_campaign": "ab", "fbclid": "f" * MAX_LENGTH}
    assert read_tags({"gcl_id": "from-google"}) == {"gclid": "from-google"}
    assert read_tags({"gcl_id": "b", "gclid": "a"}) == {"gclid": "a"}


def test_a_form_keeps_the_tags_of_the_link_the_visitor_followed(submit):
    submit(email="a@example.com", **SPRING, won_at="2020-01-01")
    submit(email="b@example.com")
    assert Lead.objects.get(email="a@example.com").campaign_tags == SPRING
    assert Lead.objects.get(email="b@example.com").campaign_tags == {}


def test_a_repeat_enquiry_keeps_the_first_campaign(submit):
    submit(email="a@example.com", **SPRING)
    submit(email="a@example.com", utm_campaign="Autumn")
    assert Lead.objects.get().campaign_tags == SPRING


def test_a_webhook_keeps_the_tags_and_the_enquiry_text(org_a, unauthenticated_client):
    intake = LeadIntake.objects.create(
        org=org_a, name="Site", key="K" * 40, default_source="web form"
    )
    response = unauthenticated_client.post(
        f"/api/public/leads/{intake.pk}/",
        {"email": "a@example.com", **SPRING},
        format="json",
        HTTP_AUTHORIZATION="Bearer " + "K" * 40,
    )
    assert response.status_code == 201, response.content
    lead = Lead.objects.get()
    assert lead.campaign_tags == SPRING
    assert "Spring sale" in lead.description


def test_the_script_and_the_frame_send_the_tags(form, unauthenticated_client):
    base = f"/api/public/forms/{form.org_id}/{form.id}"
    for path in ("embed.js", "embed/"):
        response = unauthenticated_client.get(f"{base}/{path}")
        assert response.status_code == 200, path
        text = response.content.decode()
        assert "URLSearchParams(window.location.search)" in text
        for name in SPRING:
            assert name in text


def test_no_client_can_set_the_tags(org_a, admin_client):
    lead = Lead.objects.create(
        org=org_a, first_name="A", title="T", status="assigned", campaign_tags=SPRING
    )
    response = admin_client.patch(
        f"/api/leads/{lead.pk}/", {"campaign_tags": {}, "title": "U"}, format="json"
    )
    assert response.status_code == 200, response.content
    lead.refresh_from_db()
    assert (lead.title, lead.campaign_tags) == ("U", SPRING)
    body = admin_client.get(f"/api/leads/{lead.pk}/").json()
    assert body["lead_obj"]["campaign_tags"] == SPRING


def test_conversion_carries_the_tags_to_the_contact_and_the_deal(org_a, admin_client):
    lead = Lead.objects.create(
        org=org_a,
        first_name="A",
        last_name="B",
        title="T",
        company_name="Acme",
        email="a@example.com",
        status="assigned",
        opportunity_amount=10,
        campaign_tags=SPRING,
    )
    response = admin_client.patch(
        f"/api/leads/{lead.pk}/", {"status": "converted"}, format="json"
    )
    assert response.status_code == 200, response.content
    contact, deal = Contact.objects.get(), Opportunity.objects.get()
    assert contact.campaign_tags == deal.campaign_tags == SPRING
    body = admin_client.get(f"/api/contacts/{contact.pk}/").json()
    assert body["contact_obj"]["campaign_tags"] == SPRING
    body = admin_client.get(f"/api/opportunities/{deal.pk}/").json()
    assert body["opportunity_obj"]["campaign_tags"] == SPRING


def test_the_list_narrows_to_one_campaign(org_a, admin_client):
    for name, tags in (("In", SPRING), ("Other", {"utm_campaign": "X"}), ("None", {})):
        Lead.objects.create(
            org=org_a, first_name=name, status="assigned", campaign_tags=tags
        )
    body = admin_client.get("/api/leads/?campaign=Spring sale").json()
    names = [r["first_name"] for r in body["open_leads"]["open_leads"]]
    assert names == ["In"]


def _lead(org, campaign, **fields):
    return Lead.objects.create(
        org=org,
        first_name="A",
        campaign_tags={"utm_campaign": campaign} if campaign else {},
        **fields,
    )


def test_an_admin_sees_what_each_campaign_brought(
    org_a, org_b, admin_client, user_client
):
    now = timezone.now()
    _lead(org_a, "Spring", won_at=now)
    _lead(org_a, "Spring", lost_at=now)
    _lead(org_a, "Spring")
    _lead(org_a, "Autumn")
    _lead(org_a, None, won_at=now)
    _lead(org_b, "Theirs")
    old = _lead(org_a, "Old")
    Lead.objects.filter(pk=old.pk).update(created_at=now - timezone.timedelta(days=60))

    free = {"spend": None, "cost_per_lead": None, "cost_per_win": None}
    assert admin_client.get(OUTCOMES).json()["campaigns"] == [
        {
            "campaign": "Spring",
            "won": 1,
            "lost": 1,
            "new_leads": 3,
            "win_rate": 50,
            **free,
        },
        {
            "campaign": "Autumn",
            "won": 0,
            "lost": 0,
            "new_leads": 1,
            "win_rate": None,
            **free,
        },
    ]
    assert user_client.get(OUTCOMES).json()["campaigns"] is None


def test_a_flood_of_made_up_campaigns_stays_short(org_a, admin_client):
    for n in range(MAX_ROWS + 5):
        _lead(org_a, f"c{n}")
    assert len(admin_client.get(OUTCOMES).json()["campaigns"]) == MAX_ROWS

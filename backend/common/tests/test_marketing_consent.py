"""Marketing consent: who can record it, what stamps it, and what never undoes
a withdrawal."""

import csv
import io

import pytest
from django.core.cache import cache
from django.utils import timezone

from common.marketing_consent import BY_HAND
from common.models import RecordChange
from contacts.models import Contact
from leads.models import Lead
from webforms.models import WebForm, WebFormField, WebFormSubmission

pytestmark = pytest.mark.django_db

WORDS = "Email me <b>offers</b> & news"


@pytest.fixture(autouse=True)
def _fresh_throttles():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def form(org_a):
    form = WebForm.objects.create(
        name="Contact us", org=org_a, is_published=True, consent_text=WORDS
    )
    for order, name in enumerate(("email", "phone")):
        WebFormField.objects.create(
            form=form,
            org=org_a,
            source=WebFormField.SOURCE_LEAD,
            lead_field=name,
            label=name,
            order=order,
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


@pytest.fixture(params=["lead", "contact"])
def record(request, org_a):
    model = {"lead": Lead, "contact": Contact}[request.param]
    return model.objects.create(org=org_a, first_name="Asha", email="asha@example.com")


def _url(record):
    return f"/api/{'leads' if isinstance(record, Lead) else 'contacts'}/{record.pk}/"


# ------------------------------------------------------------------ by hand


def test_a_change_stamps_the_date_and_source(admin_client, record):
    before = timezone.now()
    body = {
        "marketing_consent": "given",
        "marketing_consent_at": "2001-01-01T00:00:00Z",
        "marketing_consent_source": "Forged",
    }
    assert admin_client.patch(_url(record), body, format="json").status_code == 200
    record.refresh_from_db()
    assert record.marketing_consent == "given"
    assert record.marketing_consent_source == BY_HAND
    given_at = record.marketing_consent_at
    assert given_at >= before

    # The same answer again, and an edit that leaves it out, keep the stamp.
    for body in ({"marketing_consent": "given"}, {"first_name": "Usha"}):
        assert admin_client.patch(_url(record), body, format="json").status_code == 200
    record.refresh_from_db()
    assert record.marketing_consent_at == given_at

    admin_client.patch(_url(record), {"marketing_consent": "withdrawn"}, format="json")
    record.refresh_from_db()
    assert record.marketing_consent_at > given_at
    admin_client.patch(_url(record), {"marketing_consent": ""}, format="json")
    record.refresh_from_db()
    assert record.marketing_consent_at is None
    assert record.marketing_consent_source == ""

    answers = [
        row.changes["marketing_consent"]["new"]
        for row in RecordChange.objects.filter(record_id=record.pk)
        if "marketing_consent" in row.changes
    ]
    assert len(answers) == 3


def test_an_unknown_answer_is_refused(admin_client, record):
    response = admin_client.patch(
        _url(record), {"marketing_consent": "maybe"}, format="json"
    )
    assert response.status_code == 400
    record.refresh_from_db()
    assert record.marketing_consent == ""


@pytest.mark.parametrize("root", ["leads", "contacts"])
def test_a_new_record_can_carry_it(admin_client, root):
    body = {"first_name": "Asha", "last_name": "Rao", "email": "n@example.com"}
    response = admin_client.post(
        f"/api/{root}/", {**body, "marketing_consent": "given"}, format="json"
    )
    assert response.status_code in (200, 201), response.data
    model = Lead if root == "leads" else Contact
    made = model.objects.get(email="n@example.com")
    assert (made.marketing_consent, made.marketing_consent_source) == (
        "given",
        BY_HAND,
    )


# ------------------------------------------------------------------ web forms


def test_a_ticked_box_is_recorded_with_its_wording(submit):
    submit(email="a@example.com", marketing_consent="yes")
    lead = Lead.objects.get(email="a@example.com")
    assert lead.marketing_consent == "given"
    assert lead.marketing_consent_source == "Web form: Contact us"
    assert lead.marketing_consent_at is not None
    assert WebFormSubmission.objects.get().payload["marketing_consent"] == WORDS


@pytest.mark.parametrize(
    "sent", [{}, {"marketing_consent": ""}, {"marketing_consent": ["yes"]}]
)
def test_an_unticked_box_records_nothing(submit, sent):
    submit(email="a@example.com", **sent)
    assert Lead.objects.get().marketing_consent == ""
    assert "marketing_consent" not in WebFormSubmission.objects.get().payload


def test_a_form_that_does_not_ask_records_nothing(submit, form):
    WebForm.objects.update(consent_text="")
    submit(email="a@example.com", marketing_consent="yes")
    assert Lead.objects.get().marketing_consent == ""


def test_a_form_never_undoes_a_withdrawal(submit, org_a):
    lead = Lead.objects.create(
        org=org_a, email="a@example.com", marketing_consent="withdrawn"
    )
    submit(email="A@example.com", marketing_consent="yes")
    lead.refresh_from_db()
    assert lead.marketing_consent == "withdrawn"


def test_a_repeat_enquiry_can_give_it_but_only_for_its_own_address(submit, org_a):
    known = Lead.objects.create(org=org_a, email="a@example.com", phone="+12025550123")
    submit(email="b@example.com", phone="+12025550123", marketing_consent="yes")
    known.refresh_from_db()
    assert known.marketing_consent == ""
    submit(email="a@example.com", marketing_consent="yes")
    known.refresh_from_db()
    assert known.marketing_consent == "given"


def test_a_converted_leads_contact_takes_it(submit, org_a):
    Lead.objects.create(org=org_a, email="a@example.com", status="converted")
    contact = Contact.objects.create(
        org=org_a, first_name="Asha", email="a@example.com"
    )
    submit(email="a@example.com", marketing_consent="yes")
    contact.refresh_from_db()
    assert contact.marketing_consent == "given"


def test_both_embeds_show_the_box_unticked_and_escaped(unauthenticated_client, form):
    base = f"/api/public/forms/{form.org_id}/{form.id}"
    page = unauthenticated_client.get(f"{base}/embed/").content.decode()
    assert 'name="marketing_consent" value="yes">' in page
    assert "&lt;b&gt;offers&lt;/b&gt; &amp; news" in page
    assert "<b>offers" not in page
    script = unauthenticated_client.get(f"{base}/embed.js").content.decode()
    assert '"consentText": "Email me' in script

    WebForm.objects.update(consent_text="")
    page = unauthenticated_client.get(f"{base}/embed/").content.decode()
    assert 'type="checkbox"' not in page
    script = unauthenticated_client.get(f"{base}/embed.js").content.decode()
    assert '"consentText": ""' in script


def test_a_ticket_form_does_not_ask(form):
    form.target = WebForm.TARGET_TICKET
    assert not form.asks_consent


def test_an_admin_sets_the_wording(admin_client, user_client, form):
    url = f"/api/webforms/{form.pk}/"
    body = {"consent_text": "Send me news"}
    assert user_client.put(url, body, format="json").status_code == 403
    response = admin_client.put(url, body, format="json")
    assert response.status_code == 200, response.data
    form.refresh_from_db()
    assert form.consent_text == "Send me news"


# -------------------------------------------------------- conversion and merge


@pytest.mark.parametrize(
    ("lead_has", "contact_has", "kept"),
    [
        ("given", None, "given"),
        ("given", "", "given"),
        ("given", "withdrawn", "withdrawn"),
        ("withdrawn", "given", "withdrawn"),
        ("", "given", "given"),
    ],
)
def test_conversion(admin_client, org_a, lead_has, contact_has, kept):
    lead = Lead.objects.create(
        org=org_a,
        first_name="Asha",
        company_name="Rao",
        email="a@example.com",
        status="assigned",
        marketing_consent=lead_has,
        marketing_consent_source="Web form: X",
    )
    if contact_has is not None:
        Contact.objects.create(
            org=org_a,
            first_name="Asha",
            email="a@example.com",
            marketing_consent=contact_has,
        )
    response = admin_client.patch(
        f"/api/leads/{lead.pk}/", {"status": "converted"}, format="json"
    )
    assert response.status_code == 200, response.data
    assert Contact.objects.get(email="a@example.com").marketing_consent == kept


@pytest.mark.parametrize(
    ("keeper_has", "loser_has", "kept"),
    [
        ("", "given", "given"),
        ("given", "withdrawn", "withdrawn"),
        ("withdrawn", "given", "withdrawn"),
        ("given", "", "given"),
    ],
)
def test_merge(admin_client, org_a, keeper_has, loser_has, kept):
    keeper, loser = (
        Contact.objects.create(
            org=org_a,
            first_name=f"P{i}",
            email=f"p{i}@example.com",
            marketing_consent=has,
            marketing_consent_source=has and f"from {i}",
        )
        for i, has in enumerate((keeper_has, loser_has))
    )
    response = admin_client.post(
        f"/api/contacts/{keeper.pk}/merge/", {"merge_id": str(loser.pk)}, format="json"
    )
    assert response.status_code == 200, response.data
    keeper.refresh_from_db()
    assert keeper.marketing_consent == kept
    source = "from 0" if keeper_has == kept else "from 1"
    assert keeper.marketing_consent_source == source


# ------------------------------------------------------------ finding people


@pytest.mark.parametrize("root", ["leads", "contacts"])
def test_filter_and_export(admin_client, org_a, root):
    model = Lead if root == "leads" else Contact
    for has in ("given", "withdrawn", ""):
        model.objects.create(
            org=org_a,
            first_name=has or "none",
            email=f"{has}x@example.com",
            marketing_consent=has,
        )
    for asked, names in (
        ("given", {"given"}),
        ("withdrawn", {"withdrawn"}),
        ("none", {"none"}),
        ("bogus", set()),
        ("", {"given", "withdrawn", "none"}),
    ):
        response = admin_client.get(f"/api/{root}/export/?marketing_consent={asked}")
        text = b"".join(response.streaming_content).decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
        assert {r["Email"].split("x@")[0] or "none" for r in rows} == names, asked
        if asked == "given":
            assert rows[0]["Marketing consent"] == "Given"

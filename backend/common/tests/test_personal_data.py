"""One person's data as a ZIP: what is in it, what never is, and who may ask."""

import io
import json
import uuid
import zipfile
from datetime import timedelta

import pytest
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.test import APIClient

from cases.models import Case, EmailMessage
from common import personal_data
from common.audit_log import SecurityAuditLog
from common.models import (
    Attachments,
    Comment,
    PersonalAccessToken,
    PortalLoginToken,
)
from common.testing import set_modules_off
from contacts.models import Contact
from interactions.models import Interaction
from invoices.models import Invoice
from leads.models import Lead

pytestmark = pytest.mark.django_db


def _url(record):
    root = "leads" if isinstance(record, Lead) else "contacts"
    return f"/api/{root}/{record.pk}/personal-data/"


def _open(response):
    assert response.status_code == 200, response.content
    archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
    assert archive.testzip() is None
    return archive, json.loads(archive.read("data.json"))


def _attach(org, record, name="scan.pdf", content=b"the file"):
    row = Attachments(
        org=org,
        file_name=name,
        content_type=ContentType.objects.get_for_model(type(record)),
        object_id=record.pk,
    )
    row.attachment.save("scan.pdf", ContentFile(content), save=False)
    row.save()
    return row


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def asha(org_a):
    return Contact.objects.create(
        org=org_a, first_name="Asha", last_name="Rao", email="asha@example.com"
    )


def test_every_link_to_a_person_is_exported():
    """A link added later fails here until `SECTIONS` takes it in."""
    handled = {
        (s.model, link)
        for s in personal_data.SECTIONS
        for link in (s.contact, s.lead)
        if link
    } | {
        # Named on the contact itself, or gathered on their own.
        ("leads.Lead", "contacts"),
        ("cases.Case", "contacts"),
        # Written on a ticket, whose comments are all taken.
        ("common.Comment", "commented_by_contact"),
        # An organization, not the person.
        ("accounts.Account", "contacts"),
        # Whether an email in `emails_sent` went out.
        ("accounts.AccountEmailLog", "contact"),
    }
    links = {
        (r.related_model._meta.label, r.field.name)
        for model in (Contact, Lead)
        for r in model._meta.related_objects
    }
    assert links == handled


def test_no_section_exports_a_secret():
    for section in personal_data.SECTIONS:
        model = apps.get_model(section.model)
        shown = personal_data._plain(model(), {})
        assert not [n for n in shown if "token" in n or "hash" in n], section


def test_a_contact_comes_with_their_records_and_files(
    admin_client, org_a, admin_profile, asha
):
    ticket = Case.objects.create(
        org=org_a, name="Broken door", status="New", priority="Low"
    )
    ticket.contacts.add(asha)
    EmailMessage.objects.create(
        org=org_a,
        case=ticket,
        direction="inbound",
        message_id="<1@x>",
        from_address=asha.email,
        subject="It broke",
        received_at=timezone.now(),
    )
    Interaction.objects.create(
        org=org_a, kind="call", contact=asha, home="contact", subject="Rang"
    )
    Comment.objects.create(
        org=org_a,
        comment="Prefers mornings",
        content_type=ContentType.objects.get_for_model(Contact),
        object_id=asha.pk,
        commented_by=admin_profile,
    )
    invoice = Invoice.objects.create(
        org=org_a, invoice_title="Door", contact=asha, client_name="Asha"
    )
    PortalLoginToken.objects.create(
        org=org_a,
        contact=asha,
        code_hash="HASHED",
        expires_at=timezone.now() + timedelta(hours=1),
        ip_address="203.0.113.9",
    )
    on_contact = _attach(org_a, asha, "../../évil name.pdf")
    _attach(org_a, ticket, content=b"door")

    response = admin_client.get(_url(asha))
    assert "attachment" in response["Content-Disposition"]
    archive, data = _open(response)

    assert [c["email"] for c in data["contacts"]] == ["asha@example.com"]
    assert [t["name"] for t in data["tickets"]] == ["Broken door"]
    assert [e["subject"] for e in data["ticket_emails"]] == ["It broke"]
    assert [i["subject"] for i in data["interactions"]] == ["Rang"]
    assert [(c["comment"], c["on"]) for c in data["comments"]] == [
        ("Prefers mornings", "contact")
    ]
    assert data["comments"][0]["commented_by"] == str(admin_profile)
    assert [i["invoice_title"] for i in data["invoices"]] == ["Door"]
    assert data["invoices"][0]["line_items"] == []
    assert data["portal_sign_ins"][0]["ip_address"] == "203.0.113.9"

    assert {archive.read(f["path"]) for f in data["files"]} == {b"the file", b"door"}
    assert all(n.count("/") <= 1 and ".." not in n[:9] for n in archive.namelist())
    assert any(str(on_contact.pk) in n for n in archive.namelist())

    text = archive.read("data.json").decode()
    assert "HASHED" not in text
    assert str(invoice.public_token) not in text


def test_a_lead_and_the_contact_it_became_come_together(admin_client, org_a, asha):
    lead = Lead.objects.create(
        org=org_a, first_name="Asha", email="ASHA@example.com", status="converted"
    )
    colleague = Contact.objects.create(
        org=org_a, first_name="Ben", email="ben@example.com"
    )
    lead.contacts.add(asha, colleague)
    for record in (lead, asha):
        _, data = _open(admin_client.get(_url(record)))
        assert [c["first_name"] for c in data["contacts"]] == ["Asha"]
        assert [row["id"] for row in data["leads"]] == [str(lead.pk)]


def test_people_without_an_email_or_phone_are_not_taken_for_each_other(
    admin_client, org_a
):
    lead = Lead.objects.create(org=org_a, first_name="Asha", status="assigned")
    lead.contacts.add(Contact.objects.create(org=org_a, first_name="Ben"))
    _, data = _open(admin_client.get(_url(lead)))
    assert data["contacts"] == []


def test_someone_elses_records_stay_out(admin_client, org_a, asha):
    other = Contact.objects.create(org=org_a, first_name="Ben", email="b@example.com")
    Interaction.objects.create(
        org=org_a, kind="call", contact=other, home="contact", subject="Not hers"
    )
    archive, _ = _open(admin_client.get(_url(asha)))
    assert "Not hers" not in archive.read("data.json").decode()


def test_a_missing_or_oversized_file_is_named_without_a_copy(
    admin_client, org_a, asha, monkeypatch
):
    gone = _attach(org_a, asha, "gone.pdf")
    _attach(org_a, asha, "small.pdf", b"1234")
    _attach(org_a, asha, "big.pdf", b"12345678")
    # Last, or the next upload would take over its place.
    gone.attachment.storage.delete(gone.attachment.name)
    monkeypatch.setattr(personal_data, "MAX_FILE_BYTES", 10)
    archive, data = _open(admin_client.get(_url(asha)))
    copied = {f["name"]: f["path"] is not None for f in data["files"]}
    assert copied == {"gone.pdf": False, "small.pdf": True, "big.pdf": False}
    assert len(archive.namelist()) == 2


def test_a_switched_off_module_is_still_exported(admin_client, org_a, asha):
    ticket = Case.objects.create(org=org_a, name="Door", status="New", priority="Low")
    ticket.contacts.add(asha)
    set_modules_off(org_a, "tickets")
    _, data = _open(admin_client.get(_url(asha)))
    assert [t["name"] for t in data["tickets"]] == ["Door"]


def test_an_export_is_audited_without_the_name(admin_client, org_a, asha):
    _open(admin_client.get(_url(asha)))
    row = SecurityAuditLog.objects.get(event_type="PERSON_EXPORTED")
    assert (row.org, row.metadata["record_id"]) == (org_a, str(asha.pk))
    assert "Asha" not in row.description + json.dumps(row.metadata)


def test_only_an_admin_may_export(user_client, user_profile, asha):
    asha.assigned_to.add(user_profile)
    assert user_client.get(f"/api/contacts/{asha.pk}/").status_code == 200
    assert user_client.get(_url(asha)).status_code == 403
    assert not SecurityAuditLog.objects.filter(event_type="PERSON_EXPORTED").exists()


def test_an_app_member_may_not_export(admin_client, admin_profile, asha):
    type(admin_profile).all_objects.filter(pk=admin_profile.pk).update(is_app=True)
    assert admin_client.get(_url(asha)).status_code in (401, 403)


def test_another_org_and_an_unknown_id_are_not_found(org_b_client, admin_client, asha):
    assert org_b_client.get(_url(asha)).status_code == 404
    unknown = Contact(id=uuid.uuid4())
    assert admin_client.get(_url(unknown)).status_code == 404


def test_signed_out_is_refused(unauthenticated_client, asha):
    assert unauthenticated_client.get(_url(asha)).status_code in (401, 403)


@pytest.mark.parametrize(
    ("scopes", "status"), [(["contacts:read"], 403), (["*:read"], 200)]
)
def test_a_token_needs_every_read_scope(admin_profile, asha, scopes, status):
    raw, _ = PersonalAccessToken.generate(admin_profile, "Sync", scopes)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    assert client.get(_url(asha)).status_code == status


def test_what_a_conversion_moved_to_the_account_is_still_theirs(
    admin_client, admin_profile, org_a
):
    lead = Lead.objects.create(
        org=org_a, first_name="Asha", email="asha@example.com", status="assigned"
    )
    _attach(org_a, lead, content=b"early")
    response = admin_client.patch(
        f"/api/leads/{lead.pk}/", {"status": "converted"}, format="json"
    )
    assert response.status_code == 200
    contact = Contact.objects.get()
    _attach(org_a, contact.account, content=b"the company's")
    archive, data = _open(admin_client.get(_url(contact)))
    assert [archive.read(f["path"]) for f in data["files"]] == [b"early"]

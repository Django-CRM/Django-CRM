"""Erasing one person: nothing of theirs is left where it should not be, what
others need stays, and who may do it."""

import json
import uuid
from datetime import timedelta

import pytest
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account, AccountEmail
from cases.models import Case, CsatSurvey, EmailMessage
from common import personal_data
from common.audit_log import SecurityAuditLog
from common.models import (
    Activity,
    Attachments,
    Comment,
    Notification,
    PersonalAccessToken,
    PortalLoginToken,
    RecordChange,
)
from contacts.models import Contact
from interactions.models import Interaction
from invoices.models import Invoice, RecurringInvoice
from leads.models import Lead, LeadIntake, LeadIntakeEvent
from opportunity.models import Opportunity
from tasks.models import Task
from webforms.models import WebForm, WebFormSubmission
from webhooks.models import WebhookDelivery, WebhookEndpoint

pytestmark = pytest.mark.django_db

YES = {"confirm": "ERASE"}
EMAIL = "asha.rao@example.com"
PHONE = "+12025550123"


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def commits(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def asha(org_a):
    return Contact.objects.create(
        org=org_a, first_name="Asha", last_name="Rao", email=EMAIL, phone=PHONE
    )


def _url(record):
    root = "leads" if isinstance(record, Lead) else "contacts"
    return f"/api/{root}/{record.pk}/personal-data/"


def _erase(client, record):
    response = client.post(_url(record), YES, format="json")
    assert response.status_code == 200, response.content
    return response.json()["kept"]


def _on(model, record, **values):
    kind = ContentType.objects.get_for_model(type(record))
    return model(org=record.org, content_type=kind, object_id=record.pk, **values)


def _comment(record, text, **values):
    row = _on(Comment, record, comment=text, **values)
    row.save()
    return row


def _attach(record):
    row = _on(Attachments, record, file_name="scan.pdf")
    row.attachment.save("scan.pdf", ContentFile(b"x"), save=False)
    row.save()
    return row


def _ticket(org, name, *contacts):
    ticket = Case.objects.create(
        org=org, name=name, status="New", priority="Low", description=f"From {EMAIL}"
    )
    ticket.contacts.add(*contacts)
    return ticket


def _tables_with(*words):
    """Every table still holding one of `words` in any column."""
    found = set()
    for model in apps.get_models(include_auto_created=True):
        for row in model._base_manager.values():
            # A hash's random salt or a signed token can spell a short name.
            row.pop("password", None)
            row.pop("token", None)
            text = json.dumps(row, default=str).casefold()
            found |= {model._meta.label for word in words if word.casefold() in text}
    return found


def test_no_table_still_names_them_but_the_kept_invoices(
    admin_client, admin_profile, org_a, asha, commits
):
    """Fails when a new table starts copying a person's details."""
    endpoint = WebhookEndpoint.objects.create(
        org=org_a, url="https://example.com/x", events=["contact.updated"]
    )
    WebhookDelivery.objects.create(
        org=org_a,
        endpoint=endpoint,
        event="contact.updated",
        event_id=uuid.uuid4(),
        payload={"data": {"id": str(asha.pk), "email": EMAIL}},
    )
    lead = Lead.objects.create(
        org=org_a, first_name="Asha", last_name="Rao", email=EMAIL, status="assigned"
    )
    _comment(lead, "Asha Rao rang")
    moved = _attach(lead)
    assert (
        admin_client.patch(
            f"/api/leads/{lead.pk}/",
            {"status": "converted", "description": "Asha Rao wants a door"},
            format="json",
        ).status_code
        == 200
    )
    account = Account.objects.get()
    assert account.email == EMAIL
    deal = Opportunity.objects.create(
        org=org_a, name="Door - Asha Rao", stage="QUALIFICATION", account=account
    )
    deal.contacts.add(asha)
    admin_client.patch(
        f"/api/opportunities/{deal.pk}/", {"description": f"Ask {EMAIL}"}, format="json"
    )
    task = Task.objects.create(
        org=org_a, title="Call Asha Rao", status="New", priority="Low"
    )
    task.contacts.add(asha)
    admin_client.patch(
        f"/api/contacts/{asha.pk}/", {"department": "Doors"}, format="json"
    )

    ticket = _ticket(org_a, "Asha Rao's door", asha)
    _comment(ticket, "She is cross")
    on_ticket = _attach(ticket)
    EmailMessage.objects.create(
        org=org_a,
        case=ticket,
        direction="inbound",
        message_id="<1@x>",
        from_address=EMAIL,
        received_at=timezone.now(),
    )
    CsatSurvey.objects.create(
        org=org_a,
        case=ticket,
        contact=asha,
        token_hash="h",
        sent_at=timezone.now(),
        expires_at=timezone.now(),
        rating=2,
        comment="Signed, Asha Rao",
    )
    Interaction.objects.create(
        org=org_a, kind="call", contact=asha, home="contact", subject="Rang Asha Rao"
    )
    mail = AccountEmail.objects.create(
        org=org_a,
        message_subject="Hi",
        message_body="Dear Asha Rao",
        from_email="a@b.c",
    )
    mail.recipients.add(asha)
    form = WebForm.objects.create(org=org_a, name="F")
    # Never became a lead, so only its text links it to her.
    WebFormSubmission.objects.create(org=org_a, form=form, payload={"email": EMAIL})
    intake = LeadIntake.objects.create(org=org_a, name="Ads")
    LeadIntakeEvent.objects.create(
        org=org_a, intake=intake, result="created", lead=lead, payload={"n": "Asha Rao"}
    )
    PortalLoginToken.objects.create(
        org=org_a,
        contact=asha,
        code_hash="h",
        expires_at=timezone.now() + timedelta(hours=1),
    )
    Notification.objects.create(
        org=org_a,
        recipient=admin_profile,
        verb="x",
        entity_type="Contact",
        entity_id=asha.pk,
        entity_name="Asha Rao",
    )
    Invoice.objects.create(
        org=org_a, invoice_title="Door", contact=asha, client_name="Asha Rao"
    )
    SecurityAuditLog.objects.create(
        event_type="RECORD_MERGED",
        org=org_a,
        description="Merged contact A Rao into Asha Rao",
        metadata={"kept_id": str(asha.pk), "kept_name": "Asha Rao", "merged_name": "A"},
    )
    files = [moved.attachment, on_ticket.attachment]
    assert all(f.storage.exists(f.name) for f in files)

    with commits():
        kept = _erase(admin_client, asha)

    assert kept == {
        "tickets": 1,
        "shared_tickets": 0,
        "deals": 2,
        "tasks": 1,
        "invoices": 1,
        "estimates": 0,
        "recurring_invoices": 0,
        "orders": 0,
    }
    assert _tables_with("Asha Rao", EMAIL, PHONE) == {"invoices.Invoice"}
    assert not Contact.objects.exists() and not Lead.objects.exists()
    assert not any(f.storage.exists(f.name) for f in files)

    ticket.refresh_from_db()
    assert (ticket.name, ticket.description) == ("Erased ticket", "")
    assert CsatSurvey.objects.get().rating == 2
    deal.refresh_from_db()
    assert (deal.name, deal.description) == ("Door - Erased", "Ask Erased")
    task.refresh_from_db()
    assert task.title == "Call Erased"
    # The connected app is told by id alone.
    told = [d for d in WebhookDelivery.objects.all() if d.event == "contact.deleted"]
    assert all(d.payload["data"]["email"] is None for d in told)


def test_a_connected_app_hears_the_delete_without_the_name(admin_client, org_a, asha):
    WebhookEndpoint.objects.create(
        org=org_a, url="https://example.com/x", events=["contact.deleted"]
    )
    pk = str(asha.pk)
    _erase(admin_client, asha)
    data = WebhookDelivery.objects.get(event="contact.deleted").payload["data"]
    assert data["id"] == pk
    assert not {data["first_name"], data["last_name"], data["email"]} - {None}


def test_a_merged_record_goes_too(admin_client, org_a, asha):
    first, second = uuid.uuid4(), uuid.uuid4()
    for kept, merged in ((asha.pk, first), (first, second)):
        SecurityAuditLog.objects.create(
            event_type="RECORD_MERGED",
            org=org_a,
            metadata={
                "kept_id": str(kept),
                "kept_name": "Asha Rao",
                "merged_id": str(merged),
                "merged_name": "A Rao",
            },
        )
        RecordChange.objects.create(
            org=org_a,
            object_key="contact",
            record_id=merged,
            source="person",
            changes={"last_name": {"old": "Rao", "new": "X"}},
        )
    _erase(admin_client, asha)
    assert not _tables_with("Rao")


def test_another_orgs_merge_rows_are_left_alone(admin_client, org_b, asha):
    SecurityAuditLog.objects.create(
        event_type="RECORD_MERGED",
        org=org_b,
        metadata={"kept_id": str(asha.pk), "kept_name": "Theirs"},
    )
    _erase(admin_client, asha)
    row = SecurityAuditLog.objects.get(event_type="RECORD_MERGED")
    assert row.metadata["kept_name"] == "Theirs"


def test_a_lead_and_the_contact_it_became_go_together(admin_client, org_a, asha):
    lead = Lead.objects.create(org=org_a, first_name="Asha", email=EMAIL.upper())
    colleague = Contact.objects.create(org=org_a, first_name="Ben", email="b@x.com")
    lead.contacts.add(asha, colleague)
    _erase(admin_client, lead)
    assert [c.first_name for c in Contact.objects.all()] == ["Ben"]
    assert not Lead.objects.exists()


def test_a_shared_ticket_keeps_what_others_wrote(
    admin_client, admin_profile, org_a, asha
):
    ben = Contact.objects.create(org=org_a, first_name="Ben", email="ben@x.com")
    ticket = _ticket(org_a, "Door", asha, ben)
    _comment(ticket, "I am Asha", commented_by_contact=asha)
    _comment(ticket, "Asha Rao and Ben agree", commented_by=admin_profile)
    for n, sender in enumerate((EMAIL, "ben@x.com")):
        EmailMessage.objects.create(
            org=org_a,
            case=ticket,
            direction="inbound",
            message_id=f"<{n}@x>",
            from_address=sender,
            to_addresses=f"help@x.com, {EMAIL}",
            received_at=timezone.now(),
        )
    file = _attach(ticket)
    kept = _erase(admin_client, asha)
    assert (kept["tickets"], kept["shared_tickets"]) == (0, 1)
    ticket.refresh_from_db()
    assert (ticket.name, ticket.description) == ("Door", "From Erased")
    assert [c.comment for c in Comment.objects.all()] == ["Erased and Ben agree"]
    mail = EmailMessage.objects.get()
    assert (mail.from_address, mail.to_addresses) == (
        "ben@x.com",
        "help@x.com, Erased",
    )
    assert Attachments.objects.filter(pk=file.pk).exists()
    assert list(ticket.contacts.all()) == [ben]


def test_other_people_and_other_orgs_are_untouched(admin_client, org_a, org_b, asha):
    twin = Contact.objects.create(
        org=org_b, first_name="Asha", last_name="Rao", email=EMAIL
    )
    ashana = Contact.objects.create(
        org=org_a, first_name="Asha", last_name="Raoul", email=f"x{EMAIL}"
    )
    _comment(ashana, "Hers")
    theirs = Account.objects.create(org=org_b, name="Asha Rao", email=EMAIL)
    task = Task.objects.create(
        org=org_a, title="Call Asha Raoul", status="New", priority="Low"
    )
    task.contacts.add(asha, ashana)
    _erase(admin_client, asha)
    assert set(Contact.objects.all()) == {twin, ashana}
    assert Comment.objects.get().comment == "Hers"
    task.refresh_from_db()
    assert task.title == "Call Asha Raoul"
    theirs.refresh_from_db()
    assert (theirs.name, theirs.email) == ("Asha Rao", EMAIL)


def test_a_company_keeps_its_own_details(admin_client, admin_profile, org_a, asha):
    firm = Account.objects.create(
        org=org_a, name="Rao Doors", email="info@rao.com", phone="+12025550199"
    )
    firm.contacts.add(asha)
    _comment(firm, "Ask Asha Rao", commented_by=admin_profile)
    _erase(admin_client, asha)
    firm.refresh_from_db()
    assert (firm.name, firm.email, firm.phone) == (
        "Rao Doors",
        "info@rao.com",
        "+12025550199",
    )
    assert Comment.objects.get().comment == "Ask Erased"


def test_two_accounts_with_the_persons_name_do_not_collide(admin_client, org_a, asha):
    first = Account.objects.create(org=org_a, name="Asha Rao", email=EMAIL)
    second = Account.objects.create(org=org_a, name=EMAIL)
    first.contacts.add(asha)
    second.contacts.add(asha)
    _erase(admin_client, asha)
    names = set(Account.objects.values_list("name", flat=True))
    assert len(names) == 2 and all(name.startswith("Erased ") for name in names)


def test_a_person_with_one_name_and_nothing_else(admin_client, org_a):
    rose = Contact.objects.create(org=org_a, first_name="Rose")
    nobody = Contact.objects.create(org=org_a, first_name="", last_name="")
    task = Task.objects.create(
        org=org_a, title="Prices rose", status="New", priority="Low"
    )
    task.contacts.add(rose, nobody)
    _erase(admin_client, rose)
    _erase(admin_client, nobody)
    task.refresh_from_db()
    assert task.title == "Prices rose"


def test_an_active_recurring_invoice_stops_it(admin_client, org_a, asha):
    account = Account.objects.create(org=org_a, name="Rao Doors")
    today = timezone.localdate()
    bill = RecurringInvoice.objects.create(
        org=org_a,
        title="Monthly",
        account=account,
        contact=asha,
        client_name="Asha Rao",
        client_email=EMAIL,
        frequency="MONTHLY",
        start_date=today,
        next_generation_date=today,
    )
    response = admin_client.post(_url(asha), YES, format="json")
    assert response.status_code == 400
    assert "recurring invoice" in str(response.json())
    assert Contact.objects.filter(pk=asha.pk).exists()
    RecurringInvoice.objects.filter(pk=bill.pk).update(is_active=False)
    assert _erase(admin_client, asha)["recurring_invoices"] == 1


def test_the_erasure_is_audited_without_the_name(admin_client, org_a, asha):
    pk = str(asha.pk)
    _erase(admin_client, asha)
    row = SecurityAuditLog.objects.get(event_type="PERSON_ERASED")
    assert (row.org, row.metadata["record_id"]) == (org_a, pk)
    assert "Asha" not in row.description + json.dumps(row.metadata)
    assert not Activity.objects.filter(entity_id=pk).exists()
    assert not RecordChange.objects.filter(record_id=pk).exists()


@pytest.mark.parametrize("body", [{}, {"confirm": "erase"}, {"confirm": ""}, []])
def test_it_must_be_typed_out(admin_client, asha, body):
    assert admin_client.post(_url(asha), body, format="json").status_code == 400
    assert Contact.objects.filter(pk=asha.pk).exists()


def test_only_an_admin_may_erase(user_client, user_profile, asha):
    asha.assigned_to.add(user_profile)
    asha.created_by = user_profile.user
    asha.save()
    assert user_client.post(_url(asha), YES, format="json").status_code == 403
    assert Contact.objects.filter(pk=asha.pk).exists()


def test_an_app_member_may_not_erase(admin_client, admin_profile, asha):
    type(admin_profile).all_objects.filter(pk=admin_profile.pk).update(is_app=True)
    response = admin_client.post(_url(asha), YES, format="json")
    assert response.status_code in (401, 403)
    assert Contact.objects.filter(pk=asha.pk).exists()


def test_another_org_and_signed_out(
    org_b_client, unauthenticated_client, admin_client, asha
):
    assert org_b_client.post(_url(asha), YES, format="json").status_code == 404
    signed_out = unauthenticated_client.post(_url(asha), YES, format="json")
    assert signed_out.status_code in (401, 403)
    unknown = Contact(id=uuid.uuid4())
    assert admin_client.post(_url(unknown), YES, format="json").status_code == 404
    assert Contact.objects.filter(pk=asha.pk).exists()


@pytest.mark.parametrize(
    ("scopes", "status"),
    [(["contacts:write"], 403), (["*:write"], 403), (["*:read", "*:write"], 200)],
)
def test_a_token_needs_every_scope(admin_profile, asha, scopes, status):
    raw, _ = PersonalAccessToken.generate(admin_profile, "Sync", scopes)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    assert client.post(_url(asha), YES, format="json").status_code == status


def test_a_failure_part_way_erases_nothing(admin_client, org_a, asha, monkeypatch):
    file = _attach(asha)
    monkeypatch.setattr("common.personal_erasure._forget_merges", lambda *a: 1 / 0)
    admin_client.raise_request_exception = False
    assert admin_client.post(_url(asha), YES, format="json").status_code == 500
    assert Contact.objects.filter(pk=asha.pk).exists()
    assert file.attachment.storage.exists(file.attachment.name)


def test_an_apps_own_rows_are_exported_and_erased(
    admin_client, org_a, org_b, asha, monkeypatch
):
    """An installed app registers the table it keeps people in, by email."""
    monkeypatch.setattr(personal_data, "_registered", [])
    section = personal_data.Section("partners", "accounts.Account", email="email")
    personal_data.register_section(section)
    personal_data.register_section(section)
    theirs = Account.objects.create(org=org_a, name="One", email=asha.email.upper())
    others = [
        Account.objects.create(org=org_a, name="Two", email="else@example.com"),
        Account.objects.create(org=org_a, name="Three"),
        Account.objects.create(org=org_b, name="Four", email=asha.email),
    ]
    data, _ = personal_data.collect(asha)
    assert [row["name"] for row in data["partners"]] == ["One"]

    _erase(admin_client, asha)
    left = set(Account.objects.values_list("pk", flat=True))
    assert theirs.pk not in left
    assert {row.pk for row in others} <= left

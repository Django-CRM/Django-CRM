"""The recycle bin: what comes back, what does not, and who may do it."""

import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import mock

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.db import connection
from django.utils import timezone

from accounts.models import Account
from cases.models import Case, EmailMessage
from common import recycle_bin
from common.models import (
    Activity,
    Attachments,
    Comment,
    DeletedRecord,
    RecordChange,
    Tags,
)
from common.tasks import purge_recycle_bin
from common.testing import set_modules_off
from contacts.models import Contact
from interactions.models import Interaction
from invoices.models import Invoice
from leads.models import Lead
from opportunity.models import Opportunity, OpportunityLineItem
from tasks.models import Task

pytestmark = pytest.mark.django_db
BIN = "/api/recycle-bin/"


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def _kind(record):
    return ContentType.objects.get_for_model(type(record))


def _note(record, text="Called twice"):
    return Comment.objects.create(
        org=record.org, content_type=_kind(record), object_id=record.pk, comment=text
    )


def _file(record):
    return Attachments.objects.create(
        org=record.org,
        content_type=_kind(record),
        object_id=record.pk,
        file_name="a.txt",
        attachment=ContentFile(b"hello", name="a.txt"),
    )


def _lead(org, **values):
    return Lead.objects.create(
        org=org, **{"title": "Roof", "first_name": "Asha", "last_name": "Rao", **values}
    )


def _delete(client, path):
    response = client.delete(path)
    assert response.status_code == 200, response.content
    return DeletedRecord.objects.latest("created_at")


def _restore(client, entry):
    return client.post(f"{BIN}{entry.pk}/restore/")


def _state(record):
    """Every column but the date a restore moves, as the database holds it."""
    row = type(record)._base_manager.filter(pk=record.pk).values().get()
    row.pop("updated_at", None)
    return row


# What comes back


def test_a_lead_comes_back_as_it_was(
    admin_client, admin_user, admin_profile, org_a, user_profile
):
    lead = _lead(
        org_a,
        email="asha@example.com",
        opportunity_amount=Decimal("1234.50"),
        close_date=timezone.localdate(),
        custom_fields={"budget": 5, "tags": ["a", None]},
    )
    Lead.objects.filter(pk=lead.pk).update(
        created_at=timezone.now() - timedelta(days=90, microseconds=7),
        created_by=admin_user,
    )
    lead.assigned_to.add(user_profile)
    tag = Tags.objects.create(org=org_a, name="Hot", slug="hot")
    lead.tags.add(tag)
    note, file = _note(lead), _file(lead)
    task = Task.objects.create(
        org=org_a, title="Call", status="New", priority="Low", lead=lead
    )
    admin_client.patch(
        f"/api/leads/{lead.pk}/", {"city": "Pune"}, content_type="application/json"
    )
    before = _state(lead)
    history = set(RecordChange.objects.values_list("pk", flat=True))
    assert history

    entry = _delete(admin_client, f"/api/leads/{lead.pk}/")
    assert not Lead.objects.exists()
    assert not RecordChange.objects.exists()
    task.refresh_from_db()
    assert task.lead_id is None
    assert (entry.name, entry.deleted_by) == ("Roof", admin_profile)

    response = _restore(admin_client, entry)

    assert response.status_code == 200, response.content
    assert response.json() == {
        "object_key": "lead",
        "record_id": str(lead.pk),
        "links_lost": False,
    }
    assert _state(lead) == before
    lead.refresh_from_db()
    assert list(lead.assigned_to.all()) == [user_profile]
    assert list(lead.tags.all()) == [tag]
    assert timezone.now() - lead.updated_at < timedelta(minutes=1)
    task.refresh_from_db()
    assert task.lead_id == lead.pk
    assert set(RecordChange.objects.values_list("pk", flat=True)) >= history
    assert Comment.objects.filter(pk=note.pk).exists()
    assert Attachments.objects.get(pk=file.pk).attachment.read() == b"hello"
    assert not DeletedRecord.objects.exists()
    assert Activity.objects.filter(entity_id=lead.pk, action="RESTORED").count() == 1


def test_an_account_brings_back_its_deals_and_tickets(admin_client, org_a):
    account = Account.objects.create(org=org_a, name="Acme")
    contact = Contact.objects.create(org=org_a, first_name="Asha", account=account)
    account.contacts.add(contact)
    deal = Opportunity.objects.create(org=org_a, name="Roof", account=account)
    line = OpportunityLineItem.objects.create(
        org=org_a, opportunity=deal, name="Tiles", quantity=2, unit_price=10
    )
    ticket = Case.objects.create(
        org=org_a, name="Leak", status="New", priority="Normal", account=account
    )
    mail = EmailMessage.objects.create(
        org=org_a,
        case=ticket,
        direction="inbound",
        message_id="<a@b>",
        from_address="a@b.co",
        received_at=timezone.now(),
    )
    before = [_state(row) for row in (account, deal, line, ticket, mail)]

    entry = _delete(admin_client, f"/api/accounts/{account.pk}/")
    assert entry.counts == {"deal": 1, "ticket": 1}
    assert not Case.objects.exists()
    (row,) = admin_client.get(BIN).json()["results"]
    assert row["also"] == [
        {"label": "deal", "count": 1},
        {"label": "ticket", "count": 1},
    ]

    assert _restore(admin_client, entry).status_code == 200

    assert [_state(row) for row in (account, deal, line, ticket, mail)] == before
    contact.refresh_from_db()
    assert contact.account_id == account.pk
    assert list(account.contacts.all()) == [contact]


def test_a_task_comes_back_with_the_subtasks_deleted_with_it(admin_client, org_a):
    def task(title, **values):
        return Task.objects.create(
            org=org_a, title=title, status="New", priority="Low", **values
        )

    parent = task("Parent")
    child = task("Child", parent=parent)
    entry = _delete(admin_client, f"/api/tasks/{parent.pk}/?subtasks=delete")
    if Task.objects.exists():
        # The subtask stayed as a task of its own, and is linked again.
        child.refresh_from_db()
        assert child.parent_id is None
    assert _restore(admin_client, entry).status_code == 200
    child.refresh_from_db()
    assert child.parent_id == parent.pk


def test_subtasks_deleted_with_a_task_are_one_entry(org_a):
    from tasks.updates import delete_task

    parent = Task.objects.create(org=org_a, title="P", status="New", priority="Low")
    child = Task.objects.create(
        org=org_a, title="C", status="New", priority="Low", parent=parent
    )
    ids = {parent.pk, child.pk}
    delete_task(parent, with_subtasks=True)
    assert not Task.objects.exists()
    entry = DeletedRecord.objects.get()
    assert entry.counts == {"task": 1}
    recycle_bin.restore(entry, None)
    assert set(Task.objects.values_list("pk", flat=True)) == ids
    child = Task.objects.get(title="C")
    assert child.parent.title == "P"


def test_calls_logged_on_a_record_come_back(admin_client, org_a):
    contact = Contact.objects.create(org=org_a, first_name="Asha")
    call = Interaction.objects.create(
        org=org_a,
        kind="call",
        home="contact",
        contact=contact,
        direction="out",
        occurred_at=timezone.now(),
    )
    before = _state(call)
    entry = _delete(admin_client, f"/api/contacts/{contact.pk}/")
    assert not Interaction.objects.exists()
    deleted_at = timezone.now()
    assert _restore(admin_client, entry).status_code == 200
    # Its date moves, so a connected app that polls for changes sees it again.
    call.refresh_from_db()
    assert call.updated_at > deleted_at
    assert _state(call) == before


def test_bulk_deletes_can_be_restored(admin_client, org_a):
    leads = [_lead(org_a, title=f"L{n}") for n in range(2)]
    tickets = [
        Case.objects.create(org=org_a, name=f"T{n}", status="New", priority="Low")
        for n in range(2)
    ]
    for path, rows in (("leads", leads), ("cases", tickets)):
        body = {"ids": [str(row.pk) for row in rows]}
        response = admin_client.post(
            f"/api/{path}/bulk/delete/", body, content_type="application/json"
        )
        assert response.json()["deleted"] == 2, response.content
    assert DeletedRecord.objects.count() == 4
    for entry in DeletedRecord.objects.all():
        assert _restore(admin_client, entry).status_code == 200
    assert (Lead.objects.count(), Case.objects.count()) == (2, 2)


def test_a_restore_tells_connected_apps_and_runs_nothing(admin_client, org_a):
    lead = _lead(org_a)
    entry = _delete(admin_client, f"/api/leads/{lead.pk}/")
    with (
        mock.patch("webhooks.emit.record") as told,
        mock.patch("common.signals.create_activity") as saved,
    ):
        assert _restore(admin_client, entry).status_code == 200
    assert [call.args[1] for call in told.call_args_list] == ["created"]
    # `post_save` would have written one, and run rules and emails with it.
    assert not saved.called


# What is in the way


@pytest.mark.parametrize("kind", ["lead", "contact", "account"])
def test_a_taken_name_or_email_refuses(admin_client, org_a, kind):
    make, path, word = {
        "lead": (lambda: _lead(org_a, email="a@example.com"), "leads", "email"),
        "contact": (
            lambda: Contact.objects.create(
                org=org_a, first_name="A", email="a@example.com"
            ),
            "contacts",
            "email",
        ),
        "account": (
            lambda: Account.objects.create(org=org_a, name="Acme"),
            "accounts",
            "name",
        ),
    }[kind]
    first = make()
    entry = _delete(admin_client, f"/api/{path}/{first.pk}/")
    second = make()

    response = _restore(admin_client, entry)
    assert response.status_code == 409
    assert f"Another {kind} now uses the same {word}" in response.json()["errors"]
    assert DeletedRecord.objects.filter(pk=entry.pk).exists()

    second.delete()
    assert _restore(admin_client, entry).status_code == 200


def test_links_to_what_is_gone_are_dropped(admin_client, org_a, user_profile):
    lead = _lead(org_a)
    lead.assigned_to.add(user_profile)
    tag = Tags.objects.create(org=org_a, name="Hot", slug="hot")
    lead.tags.add(tag)
    account = Account.objects.create(org=org_a, name="Acme")
    contact = Contact.objects.create(org=org_a, first_name="A", account=account)
    entry = _delete(admin_client, f"/api/leads/{lead.pk}/")
    other = _delete(admin_client, f"/api/contacts/{contact.pk}/")
    tag.delete()
    account.delete()

    assert _restore(admin_client, entry).json()["links_lost"] is True
    assert _restore(admin_client, other).json()["links_lost"] is True
    lead.refresh_from_db()
    assert not lead.tags.exists()
    assert list(lead.assigned_to.all()) == [user_profile]
    contact.refresh_from_db()
    assert contact.account_id is None


def test_a_row_linked_elsewhere_since_keeps_its_new_link(admin_client, org_a):
    old, new = (Account.objects.create(org=org_a, name=name) for name in "AB")
    contact = Contact.objects.create(org=org_a, first_name="A", account=old)
    entry = _delete(admin_client, f"/api/accounts/{old.pk}/")
    Contact.objects.filter(pk=contact.pk).update(account=new)
    assert _restore(admin_client, entry).status_code == 200
    contact.refresh_from_db()
    assert contact.account_id == new.pk


def test_an_account_with_invoices_is_still_refused(admin_client, org_a):
    account = Account.objects.create(org=org_a, name="Acme")
    Invoice.objects.create(
        org=org_a, invoice_title="I", account=account, client_name="A"
    )
    response = admin_client.delete(f"/api/accounts/{account.pk}/")
    assert response.status_code == 409
    assert Account.objects.filter(pk=account.pk).exists()
    assert not DeletedRecord.objects.exists()


def test_a_copy_from_another_version_still_restores(admin_client, org_a):
    lead = _lead(org_a, city="Pune")
    entry = _delete(admin_client, f"/api/leads/{lead.pk}/")
    (saved,) = entry.data["rows"]["leads.Lead"]
    saved["dropped_column"] = "x"
    del saved["city"]
    entry.data["rows"]["gone.Model"] = [{"id": 1}]
    entry.data["links"].append({"model": "gone.Model", "field": "x", "rows": {}})
    entry.save()
    assert _restore(admin_client, entry).status_code == 200
    assert Lead.objects.get().title == "Roof"


# Who may


def test_a_member_sees_only_what_they_deleted(
    admin_client, user_client, regular_user, org_a
):
    theirs, mine = _lead(org_a, title="Theirs"), _lead(org_a, title="Mine")
    Lead.objects.filter(pk=mine.pk).update(created_by=regular_user)
    other = _delete(admin_client, f"/api/leads/{theirs.pk}/")
    own = _delete(user_client, f"/api/leads/{mine.pk}/")

    body = user_client.get(BIN).json()
    assert [row["name"] for row in body["results"]] == ["Mine"]
    assert admin_client.get(BIN).json()["count"] == 2
    assert _restore(user_client, other).status_code == 404
    assert user_client.delete(f"{BIN}{other.pk}/").status_code == 404
    # Emptying the bin is an admin's to do, so a delete can always be undone.
    assert user_client.delete(f"{BIN}{own.pk}/").status_code == 403
    assert DeletedRecord.objects.count() == 2
    assert _restore(user_client, own).status_code == 200


def test_another_org_and_a_bad_id_find_nothing(admin_client, org_b_client, org_a):
    entry = _delete(admin_client, f"/api/leads/{_lead(org_a).pk}/")
    assert org_b_client.get(BIN).json()["count"] == 0
    assert _restore(org_b_client, entry).status_code == 404
    assert org_b_client.delete(f"{BIN}{entry.pk}/").status_code == 404
    assert admin_client.post(f"{BIN}nope/restore/").status_code == 404
    assert admin_client.post(f"{BIN}{uuid.uuid4()}/restore/").status_code == 404


def test_signed_out_is_refused(unauthenticated_client):
    assert unauthenticated_client.get(BIN).status_code in (401, 403)


def test_a_second_restore_finds_nothing(admin_client, org_a):
    entry = _delete(admin_client, f"/api/leads/{_lead(org_a).pk}/")
    assert _restore(admin_client, entry).status_code == 200
    assert _restore(admin_client, entry).status_code == 404
    assert Lead.objects.count() == 1


def test_records_of_an_off_module_stay_out_of_sight(admin_client, org_a):
    ticket = Case.objects.create(org=org_a, name="T", status="New", priority="Low")
    entry = _delete(admin_client, f"/api/cases/{ticket.pk}/")
    set_modules_off(org_a, "tickets")
    assert admin_client.get(BIN).json()["count"] == 0
    assert _restore(admin_client, entry).status_code == 404


# Leaving for good


def _age(entry, days):
    DeletedRecord.objects.filter(pk=entry.pk).update(
        created_at=timezone.now() - timedelta(days=days)
    )


def _binned(client, org):
    lead = _lead(org)
    _note(lead)
    file = _file(lead)
    return _delete(client, f"/api/leads/{lead.pk}/"), file.attachment


def _gone(file):
    return (
        not DeletedRecord.objects.exists()
        and not Comment.objects.exists()
        and not Attachments.objects.exists()
        and not file.storage.exists(file.name)
    )


def test_delete_now_takes_the_notes_and_files(
    admin_client, org_a, django_capture_on_commit_callbacks
):
    entry, file = _binned(admin_client, org_a)
    with django_capture_on_commit_callbacks(execute=True):
        assert admin_client.delete(f"{BIN}{entry.pk}/").status_code == 204
    assert _gone(file)


def test_after_thirty_days_it_cannot_be_restored_and_is_purged(
    admin_client, org_a, django_capture_on_commit_callbacks
):
    entry, file = _binned(admin_client, org_a)
    _age(entry, 29)
    assert purge_recycle_bin() == 0
    assert admin_client.get(BIN).json()["count"] == 1
    _age(entry, 31)
    assert admin_client.get(BIN).json()["count"] == 0
    assert _restore(admin_client, entry).status_code == 404
    with django_capture_on_commit_callbacks(execute=True):
        assert purge_recycle_bin() == 1
    assert _gone(file)


def test_a_delete_clears_expired_entries_without_a_scheduler(admin_client, org_a):
    entry, _file = _binned(admin_client, org_a)
    _age(entry, 31)
    _delete(admin_client, f"/api/leads/{_lead(org_a).pk}/")
    assert not DeletedRecord.objects.filter(pk=entry.pk).exists()


def test_erasing_a_person_reaches_the_bin(admin_client, org_a):
    asha = Contact.objects.create(
        org=org_a, first_name="Asha", last_name="Rao", email="asha.rao@example.com"
    )
    theirs = _lead(org_a, email="asha.rao@example.com")
    linked = _lead(org_a, title="Linked", first_name="B")
    linked.contacts.add(asha)
    named = _lead(org_a, title="Ask Asha Rao", first_name="C", last_name="D")
    other = _lead(org_a, title="Other", first_name="E", last_name="F")
    for lead in (theirs, linked, named, other):
        _delete(admin_client, f"/api/leads/{lead.pk}/")

    response = admin_client.post(
        f"/api/contacts/{asha.pk}/personal-data/",
        {"confirm": "ERASE"},
        content_type="application/json",
    )

    assert response.status_code == 200, response.content
    names = set(DeletedRecord.objects.values_list("name", flat=True))
    assert names == {"Other", "Ask Erased"}
    assert "Asha Rao" not in str(
        list(DeletedRecord.objects.values_list("data", flat=True))
    )
    entry = DeletedRecord.objects.get(name="Ask Erased")
    assert _restore(admin_client, entry).status_code == 200


@pytest.mark.postgres_only
def test_the_bin_is_isolated_by_row_level_security(admin_client, org_a, org_b):
    from common.testing import clear_rls_context, set_rls_context

    _delete(admin_client, f"/api/leads/{_lead(org_a).pk}/")
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL only")
    set_rls_context(org_b)
    assert DeletedRecord.objects.count() == 0
    set_rls_context(org_a)
    assert DeletedRecord.objects.count() == 1
    clear_rls_context()

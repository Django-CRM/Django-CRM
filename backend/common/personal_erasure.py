"""Erase one person: the other half of `common.personal_data`.

It finds the same people and links. What was only about them is deleted: the
contact and lead, messages, files, form posts, and every log that copied them.
Work others still need stays: a ticket keeps its dates and status without its
text, and deals, tasks and accounts keep their own details with the person's
name, email and phone taken out. Invoices, estimates and orders are business
records the law makes a company keep, so they are left alone.

Rows that stay are changed with `update()`, which sends no webhook, runs no
automation and writes no history: each of those would copy the data again.
"""

import logging
import re

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q, TextField
from django.db.models.functions import Cast
from django.utils import timezone

from common import calculated
from common.personal_data import moved_to_account, person_records, registered_rows
from common.recycle_bin import forget_people

logger = logging.getLogger(__name__)

ERASED = "Erased"
# Columns of a deleted record's last webhook that say who it was.
_WEBHOOK_PERSONAL = (
    "title",
    "first_name",
    "last_name",
    "email",
    "phone",
    "company_name",
    "organization",
)
# What `erase` counts of the records that stay.
KEPT = (
    "tickets",
    "shared_tickets",
    "deals",
    "tasks",
    "invoices",
    "estimates",
    "recurring_invoices",
    "orders",
)
_ADDRESS = ("address_line", "city", "state", "postcode", "country")


class CannotErase(Exception):
    """Raised with a sentence that is safe to show."""


class _Traces:
    """Finds a person's name, email and phone in what is kept."""

    def __init__(self, people):
        inside, self.whole = set(), set()
        for person in people:
            names = [person.first_name or "", person.last_name or ""]
            full = " ".join(name.strip() for name in names if name.strip())
            # One word alone, such as "Rose", can be anything inside a text.
            (inside if " " in full else self.whole).add(full)
            for value in (person.email, person.phone, person.phone_e164):
                (inside if len(value or "") > 5 else self.whole).add(value or "")
        self.whole = {v.casefold() for v in self.whole | inside if v}
        found = "|".join(
            re.escape(v) for v in sorted(inside - {""}, key=len, reverse=True)
        )
        self.pattern = (
            re.compile(rf"(?<![\w.+-])(?:{found})(?!\w)", re.IGNORECASE)
            if found
            else None
        )

    def clean(self, value):
        if isinstance(value, dict):
            return {key: self.clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self.clean(item) for item in value]
        if not isinstance(value, str):
            return value
        if value.strip().casefold() in self.whole:
            return ERASED
        return self.pattern.sub(ERASED, value) if self.pattern else value


def _now(model):
    """So a connected app that polls for changes sees the row again."""
    names = {column.name for column in model._meta.concrete_fields}
    return {"updated_at": timezone.now()} if "updated_at" in names else {}


def _clean_rows(traces, rows, *columns):
    model = rows.model
    for row in rows.only(*columns):
        changed = {}
        for name in columns:
            before = getattr(row, name)
            after = traces.clean(before)
            if after != before:
                limit = getattr(model._meta.get_field(name), "max_length", None)
                changed[name] = after[:limit] if isinstance(after, str) else after
        if changed:
            model._base_manager.filter(pk=row.pk).update(**changed, **_now(model))


def _clean_accounts(traces, accounts, people):
    copied = {
        name: {value for p in people if (value := getattr(p, name))}
        for name in ("email", "phone", "description", "address_line")
    }
    for account in accounts:
        changed = {}
        for name in ("email", "phone", "description"):
            if getattr(account, name) in copied[name]:
                changed[name] = "" if name == "description" else None
        if account.address_line in copied["address_line"]:
            changed.update(dict.fromkeys(_ADDRESS))
        if "description" not in changed and account.description:
            changed["description"] = traces.clean(account.description)
        name = traces.clean(account.name)
        if name != account.name:
            # Account names are unique in an organization.
            changed["name"] = f"{name[:200]} {str(account.pk)[:8]}"
        if changed:
            type(account)._base_manager.filter(pk=account.pk).update(
                **changed, **_now(type(account))
            )


def _on(model, org, records):
    if not records:
        return model.objects.none()
    kind = ContentType.objects.get_for_model(type(records[0]))
    return model.objects.filter(
        org=org, content_type=kind, object_id__in=[r.pk for r in records]
    )


def delete_files(rows):
    """Delete the attachments and, once that is certain, what they stored."""
    from common.models import Attachments

    files = [row.attachment for row in rows if row.attachment]
    Attachments.objects.filter(pk__in=[row.pk for row in rows]).delete()

    def remove():
        for file in files:
            if Attachments.objects.filter(attachment=file.name).exists():
                continue
            try:
                file.storage.delete(file.name)
            except Exception:
                # The rows are gone, so this line is how to find the file.
                logger.exception("Could not delete the erased file %s", file.name)

    transaction.on_commit(remove)


def _drop_logs(org, ids):
    """Everything that wrote down what these records held."""
    from automation.models import AutomationRun
    from common.models import Activity, Notification, RecordChange
    from webhooks.models import WebhookDelivery

    RecordChange.objects.filter(org=org, record_id__in=ids).delete()
    Activity.objects.filter(org=org, entity_id__in=ids).delete()
    Notification.objects.filter(org=org, entity_id__in=ids).delete()
    AutomationRun.objects.filter(org=org, record_id__in=ids).delete()
    texts = [str(pk) for pk in ids]
    WebhookDelivery.objects.filter(
        Q(payload__data__id__in=texts) | Q(payload__data__ticket_id__in=texts), org=org
    ).delete()


def _clean_logs(traces, org, ids):
    from automation.models import AutomationRun
    from common.models import Activity, Notification, RecordChange
    from webhooks.models import WebhookDelivery

    def clean(rows, *columns):
        _clean_rows(traces, rows, *columns)

    clean(RecordChange.objects.filter(org=org, record_id__in=ids), "changes")
    clean(
        Activity.objects.filter(org=org, entity_id__in=ids),
        "entity_name",
        "description",
        "metadata",
    )
    clean(
        Notification.objects.filter(org=org, entity_id__in=ids), "entity_name", "data"
    )
    clean(
        AutomationRun.objects.filter(org=org, record_id__in=ids),
        "record_name",
        "answer",
        "steps",
    )
    clean(
        WebhookDelivery.objects.filter(
            org=org, payload__data__id__in=[str(pk) for pk in ids]
        ),
        "payload",
    )


def _forget_merges(org, ids):
    """Take the names out of the audit log's merges into `ids`. Gives the ids
    of the records merged away, whose own logs may still be there."""
    from common.audit_log import SecurityAuditLog

    merged, into = set(), [str(pk) for pk in ids]
    while into:
        rows = list(
            SecurityAuditLog.objects.filter(
                event_type="RECORD_MERGED", org=org, metadata__kept_id__in=into
            )
        )
        for row in rows:
            entity = row.metadata.get("entity", "record")
            row.metadata = {**row.metadata, "kept_name": ERASED, "merged_name": ERASED}
            row.description = f"Merged one {entity} into another, since erased"
            row.save(update_fields=["metadata", "description"])
        found = {row.metadata.get("merged_id") for row in rows} - {None, *merged}
        merged |= found
        into = list(found)
    return merged


def _mentioning(model, org, people):
    """Stored posts with one of their email addresses in them."""
    match = Q(pk__in=[])
    for email in {p.email for p in people if p.email}:
        match |= Q(posted__icontains=f'"{email}"')
    return (
        model.objects.filter(org=org)
        .annotate(posted=Cast("payload", TextField()))
        .filter(match)
    )


def _erase_tickets(traces, org, contacts, leads):
    """Empty the tickets that are theirs alone, clean the ones they share.
    Gives the ids of the emptied ones and how many are shared."""
    from cases.models import Approval, Case, CsatSurvey, EmailMessage, TimeEntry
    from common.models import Attachments, Comment
    from interactions.models import Interaction

    linked = Case.objects.filter(org=org, contacts__in=contacts)
    others = Case.contacts.through.objects.filter(case__in=linked).exclude(
        contact__in=contacts
    )
    shared_ids = set(others.values_list("case_id", flat=True))
    tickets = list(linked.distinct())
    theirs = [t for t in tickets if t.pk not in shared_ids]
    shared = [t for t in tickets if t.pk in shared_ids]
    ids = [t.pk for t in theirs]
    addresses = [p.email for p in (*contacts, *leads) if p.email]

    from_them = Q(case__in=theirs)
    for address in addresses:
        from_them |= Q(from_address__iexact=address)
    EmailMessage.objects.filter(from_them, org=org).delete()
    _on(Comment, org, theirs).delete()
    Comment.objects.filter(org=org, commented_by_contact__in=contacts).delete()
    delete_files(list(_on(Attachments, org, theirs)))
    Interaction.objects.filter(org=org, case__in=theirs).delete()
    CsatSurvey.objects.filter(
        Q(case__in=theirs) | Q(contact__in=contacts), org=org
    ).update(comment="", **_now(CsatSurvey))
    Case.objects.filter(pk__in=ids).update(
        name="Erased ticket",
        description="",
        custom_fields={},
        external_thread_id=None,
        alt_thread_ids=[],
        merge_record=None,
        **_now(Case),
    )
    every = [t.pk for t in tickets]
    _clean_rows(traces, TimeEntry.objects.filter(case__in=every), "description")
    _clean_rows(traces, Approval.objects.filter(case__in=every), "note", "reason")
    kept = Case.objects.filter(pk__in=[t.pk for t in shared])
    _clean_rows(traces, kept, "name", "description")
    calculated.refresh(Case, [t.pk for t in shared], org.pk)
    _clean_rows(traces, _on(Comment, org, shared), "comment")
    _clean_rows(
        traces,
        EmailMessage.objects.filter(case__in=shared),
        "from_address",
        "to_addresses",
        "cc_addresses",
        "subject",
        "body_text",
        "body_html",
    )
    return ids, [t.pk for t in shared]


def _kept(contacts):
    """How many business records still name the person."""
    from invoices.models import Estimate, Invoice, RecurringInvoice
    from orders.models import Order

    return {
        "invoices": Invoice.objects.filter(contact__in=contacts).count(),
        "estimates": Estimate.objects.filter(contact__in=contacts).count(),
        "recurring_invoices": RecurringInvoice.objects.filter(
            contact__in=contacts
        ).count(),
        "orders": Order.objects.filter(contact__in=contacts).count(),
    }


@transaction.atomic
def erase(record):
    """Erase the person behind `record`. Gives how many of each kind of record
    were kept."""
    from accounts.models import Account, AccountEmail, AccountEmailLog
    from common.models import Attachments, Comment
    from interactions.models import Interaction
    from invoices.models import RecurringInvoice
    from leads.models import LeadIntakeEvent
    from opportunity.models import Opportunity
    from tasks.models import BoardTask, Task
    from webforms.models import WebFormSubmission
    from webhooks import emit

    org = record.org
    contacts, leads = person_records(record)
    people = [*contacts, *leads]
    if RecurringInvoice.objects.filter(
        org=org, contact__in=contacts, is_active=True
    ).exists():
        raise CannotErase(
            "This person still has an active recurring invoice, which would go on "
            "emailing them. Stop it first."
        )

    traces = _Traces(people)
    for rows in registered_rows(org, contacts, leads):
        rows.model.objects.filter(pk__in=rows.values("pk")).delete()
    kept = _kept(contacts)
    same = Q(contacts__in=contacts) | Q(primary_contacts__in=contacts)
    for person in people:
        if person.email:
            same |= Q(email__iexact=person.email)
        if person.phone:
            same |= Q(phone=person.phone)
    accounts = list(Account.objects.filter(same, org=org).distinct())
    deals = list(
        Opportunity.objects.filter(
            Q(contacts__in=contacts) | Q(account__in=accounts), org=org
        ).distinct()
    )
    tasks = list(
        Task.objects.filter(
            Q(contacts__in=contacts)
            | Q(lead__in=leads)
            | Q(account__in=accounts)
            | Q(opportunity__in=deals),
            org=org,
        ).distinct()
    )

    ticket_ids, shared_ids = _erase_tickets(traces, org, contacts, leads)

    Interaction.objects.filter(
        Q(contact__in=contacts) | Q(lead__in=leads), org=org
    ).delete()
    for model in (WebFormSubmission, LeadIntakeEvent):
        ids = _mentioning(model, org, people).values("pk")
        match = Q(lead__in=leads) | Q(pk__in=ids)
        if model is WebFormSubmission:
            match |= Q(case__in=ticket_ids)
        model.objects.filter(match, org=org).delete()
    AccountEmailLog.objects.filter(org=org, contact__in=contacts).delete()
    sent = AccountEmail.objects.filter(org=org, recipients__in=contacts).distinct()
    to_others = AccountEmail.recipients.through.objects.filter(
        accountemail__in=sent
    ).exclude(contact__in=contacts)
    shared_mail = set(to_others.values_list("accountemail_id", flat=True))
    AccountEmail.objects.filter(
        pk__in=[e.pk for e in sent if e.pk not in shared_mail]
    ).delete()
    _clean_rows(
        traces,
        AccountEmail.objects.filter(pk__in=shared_mail),
        "message_subject",
        "message_body",
        "rendered_message_body",
    )

    files = []
    for records in (contacts, leads):
        _on(Comment, org, records).delete()
        files += _on(Attachments, org, records)
    Comment.objects.filter(
        pk__in=[row.pk for _, row in moved_to_account(Comment, org, contacts)]
    ).delete()
    files += [row for _, row in moved_to_account(Attachments, org, contacts)]
    delete_files(files)

    _clean_accounts(traces, accounts, people)
    copied = {p.description for p in people if p.description}
    Opportunity.objects.filter(
        pk__in=[deal.pk for deal in deals], description__in=copied
    ).update(description="")
    for model, rows, columns in (
        (Opportunity, deals, ("name", "description", "custom_fields")),
        (Task, tasks, ("title", "description", "custom_fields")),
    ):
        _clean_rows(
            traces, model.objects.filter(pk__in=[row.pk for row in rows]), *columns
        )
    board = BoardTask.objects.filter(org=org, contact__in=contacts)
    board_ids = list(board.values_list("pk", flat=True))
    _clean_rows(traces, board, "title", "description")
    kept_ids = [row.pk for row in (*accounts, *deals, *tasks)]
    kept_ids += [*shared_ids, *board_ids]
    for model, ids in (
        (Account, [row.pk for row in accounts]),
        (Opportunity, [row.pk for row in deals]),
        (Task, [row.pk for row in tasks]),
    ):
        _clean_rows(
            traces, _on(Comment, org, list(model.objects.filter(pk__in=ids))), "comment"
        )
        # A calculated field may have joined a name or an address into its text.
        calculated.refresh(model, ids, org.pk)
    _clean_logs(traces, org, kept_ids)

    forget_people(org, people, traces)
    ids = [person.pk for person in people]
    _drop_logs(org, [*ids, *ticket_ids])
    for person in people:
        # Connected apps still hear of the delete, by id alone.
        _, build = emit.SPECS[person._meta.label_lower]
        person._webhook_snapshot = {
            name: None if name in _WEBHOOK_PERSONAL else value
            for name, value in build(person).items()
        }
        person.delete()
    # Deleting logs itself by name.
    _drop_logs(org, [*ids, *_forget_merges(org, ids)])

    return {
        "tickets": len(ticket_ids),
        "shared_tickets": len(shared_ids),
        "deals": len(deals),
        "tasks": len(tasks),
        **kept,
    }

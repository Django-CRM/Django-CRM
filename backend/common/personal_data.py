"""Everything held about one person, as a ZIP: `data.json` and their files.

It starts from a contact or a lead and takes in the leads and contacts linked
to it that share its email or phone, so a converted lead comes with the contact
it became. Records of a switched-off module are included: they are still held.

A new link to `Contact` or `Lead` must be added to `SECTIONS`; a test walks the
models and fails until it is. An installed app adds its own with
`register_section`.
"""

import json
import tempfile
import zipfile
from dataclasses import dataclass

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Q
from django.utils import timezone
from django.utils.text import get_valid_filename

# Files past this are named in `data.json` but not copied in, so one request
# cannot fill the disk or outlast the server's time limit.
MAX_FILE_BYTES = 200 * 1024 * 1024
_SPOOL_BYTES = 10 * 1024 * 1024
_CHUNK = 1024 * 1024

# Never exported, whichever model holds them.
_SECRET = ("token", "hash", "secret", "password")
_SKIPPED = {"org", "content_type", "object_id", "kanban_order", "is_sample"}


@dataclass(frozen=True)
class Section:
    name: str
    model: str
    # The links to a contact, a lead and a ticket that bring a row in.
    contact: str = ""
    lead: str = ""
    case: str = ""
    # A column holding the person's email address, where the row may have no link.
    email: str = ""
    # Rows that belong to each one, as {key: related name}.
    children: tuple[tuple[str, str], ...] = ()


SECTIONS = (
    Section("interactions", "interactions.Interaction", contact="contact", lead="lead"),
    Section("emails_sent", "accounts.AccountEmail", contact="recipients"),
    Section("ticket_emails", "cases.EmailMessage", case="case"),
    Section("satisfaction_surveys", "cases.CsatSurvey", contact="contact", case="case"),
    Section("deals", "opportunity.Opportunity", contact="contacts"),
    Section("tasks", "tasks.Task", contact="contacts", lead="lead"),
    Section("board_tasks", "tasks.BoardTask", contact="contact"),
    Section(
        "invoices",
        "invoices.Invoice",
        contact="contact",
        children=(("line_items", "line_items"), ("payments", "payments")),
    ),
    Section(
        "estimates",
        "invoices.Estimate",
        contact="contact",
        children=(("line_items", "line_items"),),
    ),
    Section(
        "recurring_invoices",
        "invoices.RecurringInvoice",
        contact="contact",
        children=(("line_items", "line_items"),),
    ),
    Section("orders", "orders.Order", contact="contact"),
    Section("form_submissions", "webforms.WebFormSubmission", lead="lead", case="case"),
    Section("webhook_enquiries", "leads.LeadIntakeEvent", lead="lead"),
    Section("portal_sign_ins", "common.PortalLoginToken", contact="contact"),
)

_registered: list[Section] = []


def register_section(section):
    """Export an installed app's rows with the person, and delete them when the
    person is erased. For its `AppConfig.ready`. Idempotent."""
    if section not in _registered:
        _registered.append(section)


def _rows_of(section, org, held):
    """The rows `section` holds on the people in `held`, `{kind: records}`."""
    match = Q(pk__in=[])
    for kind, records in held.items():
        if link := getattr(section, kind):
            match |= Q(**{f"{link}__in": records})
    if section.email:
        for person in (*held["contact"], *held["lead"]):
            if person.email:
                match |= Q(**{f"{section.email}__iexact": person.email})
    model = apps.get_model(section.model)
    return model.objects.filter(match, org=org).distinct()


def registered_rows(org, contacts, leads):
    """A queryset for each registered section, for `personal_erasure`."""
    held = {"contact": contacts, "lead": leads}
    return [_rows_of(section, org, held) for section in _registered]


def person_records(record):
    """`(contacts, leads)`: `record` and every other record of the same person.

    The same email is the same person, as it is to a lead conversion, which
    leaves no link between the lead and its contact. A phone can be an
    office's, so it counts only between records that are linked.
    """
    from contacts.models import Contact
    from leads.models import Lead

    def same(model, link):
        match = Q(pk=record.pk)
        if record.email:
            match |= Q(email__iexact=record.email)
        if record.phone_e164:
            match |= Q(phone_e164=record.phone_e164, **{link: record.pk})
        return list(model.objects.filter(match, org=record.org).distinct())

    if isinstance(record, Lead):
        return same(Contact, "lead_contacts"), same(Lead, "pk")
    return same(Contact, "pk"), same(Lead, "contacts")


def _plain(row, names):
    """A row's own columns, with each link as the name it shows. `names` keeps
    those already looked up."""
    found = {}
    for column in row._meta.concrete_fields:
        name = column.name
        if name in _SKIPPED or any(word in name for word in _SECRET):
            continue
        value = getattr(row, column.attname)
        if column.is_relation and value is not None:
            key = (column.related_model, value)
            if key not in names:
                names[key] = str(getattr(row, name))
            value = names[key]
        found[name] = value
    return found


def _person(row, names):
    return {
        **_plain(row, names),
        "assigned_to": [str(profile) for profile in row.assigned_to.all()],
        "teams": [team.name for team in row.teams.all()],
        "tags": [tag.name for tag in row.tags.all()],
    }


def _about(model, org, records):
    """The comments or attachments (`model`) on `records`."""
    if not records:
        return model.objects.none()
    kind = ContentType.objects.get_for_model(type(records[0]))
    return model.objects.filter(
        org=org, content_type=kind, object_id__in=[r.pk for r in records]
    ).order_by("created_at", "pk")


def moved_to_account(model, org, contacts):
    """`(account id, row)` for the comments or attachments a conversion moved
    from the person's lead to the account it made: older than the account."""
    from accounts.models import Account

    accounts = {
        account.pk: account.created_at
        for account in Account.objects.filter(
            Q(contacts__in=contacts) | Q(primary_contacts__in=contacts), org=org
        )
    }
    rows = model.objects.filter(
        org=org,
        content_type=ContentType.objects.get_for_model(Account),
        object_id__in=accounts,
    ).order_by("created_at", "pk")
    return [
        (row.object_id, row) for row in rows if row.created_at < accounts[row.object_id]
    ]


def _on(records, names):
    return [_plain(row, names) for row in records]


def collect(record):
    """`(data, attachments)` for the person behind `record`."""
    from cases.models import Case
    from common.models import Activity, Attachments, Comment, RecordChange

    org = record.org
    names = {}
    contacts, leads = person_records(record)
    tickets = list(
        Case.objects.filter(org=org, contacts__in=contacts)
        .distinct()
        .order_by("created_at", "pk")
    )
    data = {
        "exported_at": timezone.localtime(),
        "contacts": [_person(row, names) for row in contacts],
        "leads": [_person(row, names) for row in leads],
        "tickets": _on(tickets, names),
    }
    held = {"contact": contacts, "lead": leads, "case": tickets}
    for section in (*SECTIONS, *_registered):
        rows = _rows_of(section, org, held)
        data[section.name] = [
            {
                **_plain(row, names),
                **{
                    key: _on(getattr(row, name).all(), names)
                    for key, name in section.children
                },
            }
            for row in rows.order_by("created_at", "pk")
        ]

    data["comments"] = []
    files = []
    for name, records in (("contact", contacts), ("lead", leads), ("ticket", tickets)):
        data["comments"] += [
            {**_plain(row, names), "on": name, "on_id": row.object_id}
            for row in _about(Comment, org, records)
        ]
        files += [(name, row) for row in _about(Attachments, org, records)]
    data["comments"] += [
        {**_plain(row, names), "on": "account", "on_id": account}
        for account, row in moved_to_account(Comment, org, contacts)
    ]
    files += [
        ("account", row) for _, row in moved_to_account(Attachments, org, contacts)
    ]

    people = [("contact", row.pk) for row in contacts]
    people += [("lead", row.pk) for row in leads]
    ids = [pk for _, pk in people]
    data["change_history"] = _on(
        RecordChange.objects.filter(
            org=org, object_key__in=("contact", "lead"), record_id__in=ids
        ).order_by("created_at", "pk"),
        names,
    )
    data["activity"] = _on(
        Activity.objects.filter(
            org=org, entity_type__in=("Contact", "Lead"), entity_id__in=ids
        ).order_by("created_at", "pk"),
        names,
    )
    return data, files


def _copy(archive, row, name, room):
    """Copy a file in and give its size, or None if it is gone or too big."""
    try:
        if row.attachment.size > room:
            return None
        with row.attachment.open("rb") as source:
            content = tempfile.SpooledTemporaryFile(max_size=_SPOOL_BYTES)
            size = 0
            while chunk := source.read(_CHUNK):
                size += content.write(chunk)
    except (OSError, ValueError):
        return None
    # Read in full first: a file that fails halfway must not leave half an
    # entry behind.
    with content, archive.open(name, "w") as target:
        content.seek(0)
        while chunk := content.read(_CHUNK):
            target.write(chunk)
    return size


def write_archive(record):
    """An open temporary file holding the ZIP, at its start."""
    data, files = collect(record)
    output = tempfile.SpooledTemporaryFile(max_size=_SPOOL_BYTES)
    room = MAX_FILE_BYTES
    data["files"] = []
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for on, row in files:
            safe = get_valid_filename(row.file_name or "file").lstrip(".") or "file"
            path = f"files/{row.pk}-{safe}"
            size = _copy(archive, row, path, room)
            room -= size or 0
            data["files"].append(
                {
                    "name": row.file_name,
                    "on": on,
                    "on_id": row.object_id,
                    "added_at": row.created_at,
                    "path": None if size is None else path,
                }
            )
        archive.writestr(
            "data.json",
            json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2),
        )
    output.seek(0)
    return output

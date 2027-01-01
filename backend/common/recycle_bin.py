"""The recycle bin: a deleted record can be put back for 30 days.

A delete stays a real delete. Before it, everything the database is about to
remove or unlink is copied into one `DeletedRecord`, and a restore writes those
rows back under their old ids. So no list, search, report or unique rule has to
know that the bin exists.

Comments and attachments are not copied: they point at a record by id with no
foreign key, so they outlast the delete, belong to it again once it is back,
and are deleted with their files when it leaves the bin for good.

Only a member's own delete of a lead, contact, account, deal, ticket or task
uses the bin. A merge, an erasure (`common.personal_erasure`) and clearing
sample data delete at once.
"""

import json
from collections import defaultdict
from datetime import timedelta

from crum import get_current_request
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import IntegrityError, connection, models, router, transaction
from django.db.models.deletion import Collector
from django.utils import timezone

from common import calculated
from common.models import Activity, Attachments, Comment, DeletedRecord, RecordChange
from common.modules import available_modules, model_module
from common.object_registry import BUILT_IN
from common.permissions import is_org_admin
from common.token_access import require_token_may_delete

RETENTION_DAYS = 30
OBJECTS = {
    entry.model_label: entry
    for entry in BUILT_IN
    if entry.key in ("lead", "contact", "account", "deal", "ticket", "task")
}
# Expired entries one delete also clears, for an install with no scheduler.
_SWEEP = 20
_INSERT_BATCH = 500


class CannotRestore(Exception):
    """Raised with a sentence that is safe to show."""


def expires_at(entry):
    return entry.created_at + timedelta(days=RETENTION_DAYS)


def _cutoff():
    return timezone.now() - timedelta(days=RETENTION_DAYS)


def in_bin(profile):
    """What `profile` may see and restore: an admin everything, a member what
    they deleted. Records of a module that is off stay out of sight."""
    org = profile.org
    available = available_modules(org)
    keys = [
        entry.key
        for label, entry in OBJECTS.items()
        if model_module(label) is None or model_module(label) in available
    ]
    entries = DeletedRecord.objects.filter(
        org=org, object_key__in=keys, created_at__gt=_cutoff()
    )
    if not is_org_admin(profile):
        entries = entries.filter(deleted_by=profile)
    return entries


# Deleting


def _dump(row):
    values = {}
    for column in _columns(type(row)):
        value = column.value_from_object(row)
        if not (
            value is None
            or isinstance(column, models.JSONField)
            or isinstance(value, (bool, int, float, str))
        ):
            value = column.value_to_string(row)
        values[column.attname] = value
    return values


def _columns(model):
    """A join row's own id means nothing, so it gets a new one."""
    return [
        column
        for column in model._meta.concrete_fields
        if not column.generated
        and not (model._meta.auto_created and column.primary_key)
    ]


def _copy(records):
    """What deleting `records` removes, `{model: [row]}`, and what it unlinks,
    `[{model, field, rows: {pk: value}}]`."""
    first = records[0]
    collector = Collector(using=router.db_for_write(type(first)), origin=first)
    collector.collect(records)

    ids = defaultdict(set)
    for model, rows in collector.data.items():
        ids[model].update(row.pk for row in rows)
    for rows in collector.fast_deletes:
        ids[rows.model].update(rows.values_list("pk", flat=True))
    # Deleting a record drops its history, by id and with no foreign key.
    every = [
        pk for model, pks in ids.items() if not model._meta.auto_created for pk in pks
    ]
    ids[RecordChange].update(
        RecordChange.objects.filter(
            org_id=first.org_id, record_id__in=every
        ).values_list("pk", flat=True)
    )

    # Read again: the collector loads only the columns it needs.
    rows = {
        model._meta.label: [
            _dump(row) for row in model._base_manager.filter(pk__in=pks)
        ]
        for model, pks in ids.items()
        if pks
    }
    links = []
    for (column, _value), groups in collector.field_updates.items():
        held = {}
        for group in groups:
            pks = [row.pk for row in group]
            held.update(
                column.model._base_manager.filter(pk__in=pks).values_list(
                    "pk", column.attname
                )
            )
        if held:
            links.append(
                {
                    "model": column.model._meta.label,
                    "field": column.attname,
                    "rows": {str(pk): str(value) for pk, value in held.items()},
                }
            )
    return rows, links


@transaction.atomic
def delete(record, also=()):
    """Delete `record`, and the `also` of its own kind with it, into the bin.

    Raises `ProtectedError` where a plain delete would. Does nothing when a
    request at the same moment has already deleted it."""
    from common.signals import get_entity_name

    if not type(record)._base_manager.select_for_update().filter(pk=record.pk):
        return
    sweep(record.org_id, limit=_SWEEP)
    records = [record, *also]
    rows, links = _copy(records)
    require_token_may_delete(
        label.split(".")[1] for label in rows if label != record._meta.label
    )
    DeletedRecord.objects.create(
        org_id=record.org_id,
        object_key=OBJECTS[record._meta.label].key,
        record_id=record.pk,
        name=get_entity_name(record)[:255],
        deleted_by=getattr(get_current_request(), "profile", None),
        counts={
            entry.key: count
            for label, entry in OBJECTS.items()
            if (count := len(rows.get(label, ())) - (label == record._meta.label))
        },
        data={"rows": rows, "links": links},
    )
    for each in reversed(records):
        each.delete()


# Restoring


def _load(label, values):
    model = apps.get_model(label)
    known = {column.attname: column for column in _columns(model)}
    return model(
        **{
            name: known[name].to_python(value)
            for name, value in values.items()
            if name in known
        }
    )


def _rows(entry):
    """`{model: [instance]}`. A model or column a later version dropped is left
    out."""
    rows = {}
    for label, saved in entry.data["rows"].items():
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        rows[model] = [_load(label, values) for values in saved]
    return rows


def _links_of(row):
    return [
        column
        for column in row._meta.concrete_fields
        if column.remote_field and getattr(row, column.attname) is not None
    ]


def _drop_dead_links(entry, rows):
    """Unlink what points at something deleted since, or leave the row out when
    it cannot stand alone. Gives whether anything was lost."""
    ids = {model: {row.pk for row in held} for model, held in rows.items()}
    wanted = defaultdict(set)
    for held in rows.values():
        for row in held:
            for column in _links_of(row):
                wanted[column.related_model].add(getattr(row, column.attname))
    alive = {}
    for model, pks in wanted.items():
        found = model._base_manager.filter(pk__in=pks)
        if any(column.name == "org" for column in model._meta.concrete_fields):
            found = found.filter(org_id=entry.org_id)
        alive[model] = set(found.values_list("pk", flat=True))

    lost = False
    again = True
    while again:
        again = False
        for model, held in rows.items():
            kept = []
            for row in held:
                stands = True
                for column in _links_of(row):
                    target = column.related_model
                    value = getattr(row, column.attname)
                    if value in alive[target] or value in ids.get(target, ()):
                        continue
                    lost = True
                    if column.null:
                        setattr(row, column.attname, None)
                    else:
                        stands = False
                if stands:
                    kept.append(row)
                elif row.pk == entry.record_id:
                    raise CannotRestore(
                        "What this record belonged to no longer exists, so it "
                        "cannot be restored on its own."
                    )
            if len(kept) != len(held):
                again = True
                rows[model] = kept
                ids[model] = {row.pk for row in kept}
    return lost


def _check_free(rows):
    for model, held in rows.items():
        entry = OBJECTS.get(model._meta.label)
        for row in held if entry else ():
            try:
                row.validate_constraints()
            except ValidationError:
                what = "name" if entry.key == "account" else "email address"
                raise CannotRestore(
                    f"Another {entry.label.lower()} now uses the same {what}. "
                    "Change or delete that one first."
                ) from None


def _insert(rows):
    """Written as they were: `save()` would stamp new dates and people, send
    emails and run rules."""
    for model, held in rows.items():
        for start in range(0, len(held), _INSERT_BATCH):
            model._base_manager._insert(
                held[start : start + _INSERT_BATCH],
                fields=_columns(model),
                using=router.db_for_write(model),
                raw=True,
            )


def _link_again(entry, rows):
    ids = {str(row.pk) for held in rows.values() for row in held}
    for link in entry.data["links"]:
        try:
            model = apps.get_model(link["model"])
            column = model._meta.get_field(link["field"])
        except (LookupError, FieldDoesNotExist):
            continue
        by_value = defaultdict(list)
        for pk, value in link["rows"].items():
            if value in ids:
                by_value[value].append(pk)
        for value, pks in by_value.items():
            # A row linked to something else since keeps its new link.
            model._base_manager.filter(
                pk__in=pks, org_id=entry.org_id, **{f"{column.name}__isnull": True}
            ).update(**{column.attname: value})


@transaction.atomic
def restore(entry, profile):
    """Put the record back with all that went with it. Gives whether some link
    could not be, because what it pointed at is gone."""
    from interactions.models import Interaction
    from interactions.service import refresh_lead_response
    from leads.models import Lead
    from webhooks import emit

    rows = _rows(entry)
    lost = _drop_dead_links(entry, rows)
    _check_free(rows)
    now = timezone.now()
    shown = [
        row
        for model, held in rows.items()
        if model._meta.label in OBJECTS
        for row in held
    ]
    for row in (*shown, *rows.get(Interaction, ())):
        # So a connected app that polls for changes sees it again.
        row.updated_at = now
    try:
        with transaction.atomic():
            _insert(rows)
            connection.check_constraints(
                [model._meta.db_table for model, held in rows.items() if held]
            )
    except IntegrityError:
        raise CannotRestore(
            "Something added since this was deleted is in the way, so it cannot "
            "be restored."
        ) from None
    _link_again(entry, rows)
    for row in shown:
        # A formula may have changed while the record was in the bin.
        calculated.refresh(type(row), [row.pk], entry.org_id)
    entry.delete()

    leads = {row.lead_id for row in rows.get(Interaction, ()) if row.lead_id}
    for lead in Lead.objects.filter(pk__in=leads).select_related("org"):
        refresh_lead_response(lead)
    for row in shown:
        emit.record(row, emit.CREATED)
    root = next(row for row in shown if row.pk == entry.record_id)
    Activity.objects.create(
        user=profile,
        org_id=entry.org_id,
        action="RESTORED",
        entity_type=type(root).__name__,
        entity_id=root.pk,
        entity_name=entry.name,
    )
    return lost


# Leaving the bin for good


@transaction.atomic
def purge(entry):
    """Forget `entry`, with the comments and files that waited for it."""
    from common.personal_erasure import delete_files

    files = []
    for label, saved in entry.data["rows"].items():
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        if not isinstance(model._meta.pk, models.UUIDField):
            continue
        ids = {str(values[model._meta.pk.attname]) for values in saved}
        # A record that is live again keeps its own.
        ids -= {
            str(pk)
            for pk in model._base_manager.filter(pk__in=ids).values_list(
                "pk", flat=True
            )
        }
        of_these = {
            "org_id": entry.org_id,
            "content_type": ContentType.objects.get_for_model(model),
            "object_id__in": ids,
        }
        Comment.objects.filter(**of_these).delete()
        files += Attachments.objects.filter(**of_these)
    if files:
        delete_files(files)
    entry.delete()


def sweep(org_id, limit=None):
    """Purge what has been in one organization's bin too long."""
    expired = DeletedRecord.objects.filter(org_id=org_id, created_at__lte=_cutoff())
    entries = list(expired.order_by("created_at")[:limit])
    for entry in entries:
        purge(entry)
    return len(entries)


def forget_people(org, people, traces):
    """For an erasure: purge every entry holding one of `people` by id, email or
    phone, and take their name out of the rest."""
    marks = {str(person.pk) for person in people}
    for person in people:
        marks |= {
            value.casefold()
            for value in (person.email, person.phone, person.phone_e164)
            if len(value or "") > 5
        }
    for entry in DeletedRecord.objects.filter(org=org).iterator(chunk_size=50):
        text = json.dumps(entry.data, ensure_ascii=False).casefold()
        if any(mark in text for mark in marks):
            purge(entry)
            continue
        name, data = traces.clean(entry.name), traces.clean(entry.data)
        if (name, data) != (entry.name, entry.data):
            DeletedRecord.objects.filter(pk=entry.pk).update(name=name, data=data)

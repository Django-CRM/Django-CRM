"""Change history: who changed which field of a record, when, and from what to
what.

The first time a record is touched, what it held is noted. When the request
ends, that is compared with what the database holds now, and one `RecordChange`
row is written per record. So however many saves a request takes, it reads as
one change, and work that was rolled back leaves nothing. A rule's writes are
compared apart, when the rule ends (`common.actor.acting_for`). Outside a
request each save is compared at once.

A field gets here only by being listed in `BUILT_IN_FIELDS`: tokens and
bookkeeping columns must never be copied. Signals do not see a queryset
`update()`, so one that changes a listed field wraps itself in `tracking`.
Creating a record is not a change.
"""

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from crum import get_current_request
from django.apps import apps
from django.db import connection, models, transaction
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save

from common.actor import current_actor

logger = logging.getLogger(__name__)

CUSTOM = "custom."
MAX_TEXT = 1000
_REQUEST_ATTR = "_record_history"

_ADDRESS = ("address_line", "city", "state", "postcode", "country")
_PEOPLE = ("assigned_to", "teams", "tags")

BUILT_IN_FIELDS = {
    "leads.Lead": (
        "title salutation first_name last_name email phone job_title company_name "
        "website linkedin_url status stage source source_detail source_ref industry "
        "rating opportunity_amount currency probability close_date next_follow_up "
        "description marketing_consent"
    ).split()
    + [*_ADDRESS, *_PEOPLE, "contacts"],
    "contacts.Contact": (
        "first_name last_name email phone organization title department do_not_call "
        "marketing_consent linkedin_url account source source_detail source_ref description is_active"
    ).split()
    + [*_ADDRESS, *_PEOPLE],
    "accounts.Account": (
        "name email phone website industry number_of_employees annual_revenue "
        "currency description is_active"
    ).split()
    + [*_ADDRESS, *_PEOPLE, "contacts"],
    "opportunity.Opportunity": (
        "name account pipeline stage opportunity_type amount currency probability "
        "closed_on lead_source source_detail source_ref description is_active"
    ).split()
    + [*_PEOPLE, "contacts"],
    "cases.Case": (
        "name status priority case_type stage account parent closed_on description"
    ).split()
    + [*_PEOPLE, "contacts"],
    "tasks.Task": (
        "title status priority stage due_date account opportunity case lead project "
        "description"
    ).split()
    + [*_PEOPLE, "contacts"],
    "invoices.Invoice": (
        "invoice_title invoice_number status account contact opportunity project "
        "client_name client_email client_phone billing_address_line billing_city "
        "billing_state billing_postcode billing_country client_address_line "
        "client_city client_state client_postcode client_country subtotal "
        "discount_type discount_value discount_amount tax_rate tax_amount "
        "shipping_amount total_amount currency amount_paid issue_date due_date "
        "payment_terms po_number billing_period reminder_enabled "
        "reminder_days_before reminder_days_after reminder_frequency "
        "public_link_enabled notes terms details assigned_to teams"
    ).split(),
}


@dataclass(frozen=True)
class Tracked:
    key_for: Callable[[Any], str | None]
    # Columns, foreign keys included.
    columns: tuple[str, ...]
    relations: tuple[str, ...]


@dataclass
class Touched:
    """One record as it was before anything here changed it."""

    model: type
    key: str
    org_id: Any
    pk: Any
    created: bool = False
    columns: dict | None = None
    relations: dict[str, list] = field(default_factory=dict)


_tracked: dict[type, Tracked] = {}
# Through table -> (model, field name).
_through: dict[type, tuple[type, str]] = {}
# What a running rule has touched, apart from the request around it.
_scope: ContextVar[dict | None] = ContextVar("history_scope", default=None)
# With neither a request nor a rule, what the write in progress has touched.
_writing: ContextVar[dict | None] = ContextVar("history_writing", default=None)


def watch(model, key_for, fields: Iterable[str]) -> None:
    """Keep a history of `fields` of `model`, custom fields included.

    `key_for(record)` names its object key. An app calls it from `ready`.
    """
    columns, relations = [], []
    for name in fields:
        (relations if model._meta.get_field(name).many_to_many else columns).append(
            name
        )
    if any(f.name == "custom_fields" for f in model._meta.concrete_fields):
        columns.append("custom_fields")
    _tracked[model] = Tracked(key_for, tuple(columns), tuple(relations))
    uid = f"history_{model._meta.label}"
    pre_save.connect(_before_save, sender=model, dispatch_uid=f"{uid}_before")
    post_save.connect(_after_save, sender=model, dispatch_uid=f"{uid}_after")
    post_delete.connect(_after_delete, sender=model, dispatch_uid=f"{uid}_deleted")
    for name in relations:
        through = getattr(model, name).through
        _through[through] = (model, name)
        m2m_changed.connect(
            _relation_changed, sender=through, dispatch_uid=f"{uid}_{name}"
        )


def tracked_fields(model) -> Tracked | None:
    return _tracked.get(model)


# ------------------------------------------------------------- what was there


def _shared():
    """The rule's or the request's touched records, or None outside both."""
    scope = _scope.get()
    if scope is not None:
        return scope
    request = get_current_request()
    if request is None:
        return None
    return request.__dict__.setdefault(_REQUEST_ATTR, {})


def _begin(token):
    shared = _shared()
    if shared is not None:
        return shared
    writing = _writing.get()
    if writing is None:
        _writing.set(writing := {})
    # Anew each time: a write that failed never reached its `_end`.
    writing[token] = {}
    return writing[token]


def _end(token):
    if _shared() is None and (touched := (_writing.get() or {}).pop(token, None)):
        _write(touched)


def _touch(buffer, record):
    """The record's entry in `buffer`, or None when it has no history."""
    model = type(record)
    entry = buffer.get((model, record.pk))
    if entry is None:
        key = _tracked[model].key_for(record)
        if key is None or not record.org_id:
            return None
        entry = buffer[(model, record.pk)] = Touched(
            model, key, record.org_id, record.pk
        )
    return entry


def _note_columns(entry):
    if not entry.created and entry.columns is None:
        entry.columns = (
            entry.model._base_manager.filter(pk=entry.pk)
            .values(*_tracked[entry.model].columns)
            .first()
        )


def _related_ids(model, name, pks):
    """`{record id: [related ids]}` for one many-to-many field."""
    relation = model._meta.get_field(name)
    mine, other = relation.m2m_field_name(), relation.m2m_reverse_field_name()
    found = defaultdict(list)
    for pk, related in (
        relation.remote_field.through._base_manager.filter(**{f"{mine}__in": pks})
        .order_by()
        .values_list(f"{mine}_id", f"{other}_id")
    ):
        found[pk].append(related)
    return found


def _note_relation(entry, name):
    if not entry.created and name not in entry.relations:
        entry.relations[name] = _related_ids(entry.model, name, [entry.pk])[entry.pk]


def _before_save(sender, instance, raw=False, update_fields=None, **kwargs):
    if raw:
        return
    if update_fields is not None:
        columns = {sender._meta.get_field(c).attname for c in _tracked[sender].columns}
        if columns.isdisjoint(
            sender._meta.get_field(name).attname for name in update_fields
        ):
            return
    entry = _touch(_begin((sender, instance.pk)), instance)
    if entry is None:
        return
    if instance._state.adding:
        entry.created = True
    else:
        _note_columns(entry)


def _after_save(sender, instance, raw=False, **kwargs):
    if not raw:
        _end((sender, instance.pk))


def _after_delete(sender, instance, **kwargs):
    from common.models import RecordChange

    RecordChange.objects.filter(org_id=instance.org_id, record_id=instance.pk).delete()


def _relation_changed(sender, instance, action, reverse, pk_set, **kwargs):
    if pk_set is not None and not pk_set:
        return
    token = (sender, instance.pk)
    if action.startswith("post_"):
        _end(token)
        return
    model, name = _through[sender]
    if not reverse:
        records = [instance]
    else:
        # The other side was edited: `tag.lead_tags.add(lead)`.
        relation = model._meta.get_field(name)
        records = model._base_manager.filter(
            **{"pk__in": pk_set} if pk_set else {relation.name: instance}
        )
    buffer = _begin(token)
    for record in records:
        if entry := _touch(buffer, record):
            _note_relation(entry, name)


@contextmanager
def tracking(records):
    """Notice what the block changes on `records` in ways no signal shows:
    a queryset `update()`, or rows moved between many-to-many tables."""
    records = list(records)
    token = object()
    buffer = _begin(token)
    for record in records:
        if entry := _touch(buffer, record):
            _note_columns(entry)
            for name in _tracked[entry.model].relations:
                _note_relation(entry, name)
    yield
    _end(token)


# ---------------------------------------------------------- writing it down


def flush() -> None:
    """Write down what the rule or the request around the caller has changed."""
    shared = _shared()
    if shared:
        touched = dict(shared)
        shared.clear()
        _write(touched)


@contextmanager
def apart():
    """Keep the block's changes apart from those made before it. The block
    ends with its own `flush`."""
    flush()
    token = _scope.set({})
    try:
        yield
    finally:
        _scope.reset(token)


def _credit():
    """`(profile, source, source name)` of the change being written down."""
    from common.models import RecordChange as Change

    override = current_actor()
    if override is not None:
        return override[0], Change.AUTOMATION, override[1]
    request = get_current_request()
    if request is None:
        return None, Change.SYSTEM, ""
    profile = getattr(request, "profile", None)
    if profile is None:
        return None, Change.SYSTEM, ""
    if "/import/" in request.path:
        return profile, Change.IMPORT, ""
    if getattr(request, "_pat", None) or request.META.get("org_api_key_auth"):
        return profile, Change.API, ""
    if "/bulk/" in request.path:
        return profile, Change.BULK, ""
    return profile, Change.PERSON, ""


def _write(touched):
    """Compare each record with the database and store what differs.

    A history that cannot be written must not undo the change it is about, so
    it is logged, without the record's data.
    """
    from common.models import RecordChange

    # The caller's transaction is already lost, and the changes with it.
    if connection.needs_rollback:
        return
    try:
        with transaction.atomic():
            found = _differences([t for t in touched.values() if not t.created])
            if not found:
                return
            actor, source, name = _credit()
            RecordChange.objects.bulk_create(
                RecordChange(
                    org_id=entry.org_id,
                    object_key=entry.key,
                    record_id=entry.pk,
                    actor=actor,
                    source=source,
                    source_name=name[:120],
                    changes=changes,
                )
                for entry, changes in found
            )
    except Exception:
        logger.exception("Could not write the change history")


def _differences(entries):
    """`[(entry, {field: {"old", "new"}})]` for the entries that differ now."""
    by_model = defaultdict(list)
    for entry in entries:
        by_model[entry.model].append(entry)
    moved = []
    for model, group in by_model.items():
        pks = [e.pk for e in group]
        now = {}
        if any(e.columns for e in group):
            rows = model._base_manager.filter(pk__in=pks)
            now = {
                row["pk"]: row for row in rows.values("pk", *_tracked[model].columns)
            }
        related = {
            name: _related_ids(model, name, pks)
            for name in {name for e in group for name in e.relations}
        }
        for entry in group:
            changes = {}
            if entry.columns and entry.pk in now:
                changes = _moved_columns(entry.columns, now[entry.pk])
            for name, before in entry.relations.items():
                after = related[name][entry.pk]
                if set(before) != set(after):
                    changes[name] = (before, after)
            if changes:
                moved.append((entry, changes, now.get(entry.pk)))
    return _shown(moved)


def _moved_columns(before, after):
    changes = {}
    for name, old in before.items():
        new = after[name]
        if name == "custom_fields":
            old, new = old or {}, new or {}
            for key in {**old, **new}:
                pair = _blank(old.get(key)), _blank(new.get(key))
                if pair[0] != pair[1]:
                    changes[f"{CUSTOM}{key}"] = pair
        elif _blank(old) != _blank(new):
            changes[name] = (_blank(old), _blank(new))
    return changes


def _blank(value):
    return None if value == "" else value


def _shown(moved):
    """The changes with ids and codes replaced by the names people know them
    by, as they were called at the time."""
    wanted = defaultdict(set)
    for entry, changes, _row in moved:
        for name, pair in changes.items():
            target = None if name.startswith(CUSTOM) else _target(entry.model, name)
            if target is not None:
                for value in pair:
                    wanted[target].update(value if isinstance(value, list) else [value])
    names = {
        model: {
            row.pk: _name(row)
            for row in _with_user(model).filter(pk__in=ids - {None}).iterator()
        }
        for model, ids in wanted.items()
    }
    return [
        (
            entry,
            {
                name: {
                    "old": _value(entry, name, old, names, entry.columns),
                    "new": _value(entry, name, new, names, row),
                    **_link_ids(entry.model, name, old, new, names),
                }
                for name, (old, new) in changes.items()
            },
        )
        for entry, changes, row in moved
    ]


def _target(model, name):
    return model._meta.get_field(name).related_model


def _with_user(model):
    rows = model._base_manager.all()
    return (
        rows.select_related("user") if model._meta.label == "common.Profile" else rows
    )


def _name(row):
    from common.signals import get_entity_name

    if row._meta.label == "common.Profile":
        return row.user.name or row.user.email
    return get_entity_name(row)


def linked_object(model, name):
    """The registry entry of the records a field links to, or None for a plain
    field and for people, teams, tags and pipelines, which the org shares."""
    from common.object_registry import BUILT_IN

    target = None if name.startswith(CUSTOM) else _target(model, name)
    return target and next(
        (entry for entry in BUILT_IN if entry.model_label == target._meta.label), None
    )


def _link_ids(model, name, old, new, names):
    """The ids behind a link's names, in their order, so that a reader gets the
    names of only the records they may open."""
    if linked_object(model, name) is None:
        return {}
    known = names[_target(model, name)]

    def ids(value):
        rows = value if isinstance(value, list) else [value] if value else []
        return [str(pk) for pk in sorted(rows, key=lambda pk: known.get(pk, "Deleted"))]

    return {"old_ids": ids(old), "new_ids": ids(new)}


def _value(entry, name, value, names, row):
    if value is None:
        return None
    if not name.startswith(CUSTOM):
        target = _target(entry.model, name)
        if isinstance(value, list):
            return sorted(names[target].get(pk, "Deleted") for pk in value) or None
        if target is not None:
            return names[target].get(value, "Deleted")
        value = _code_label(entry, name, value, row)
    if isinstance(value, str):
        return value if len(value) <= MAX_TEXT else f"{value[: MAX_TEXT - 1]}…"
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _code_label(entry, name, value, row):
    """The label of a stored code: a choice, a deal's stage, a lead source."""
    model = entry.model
    if model._meta.label == "opportunity.Opportunity" and name == "stage":
        stages = apps.get_model("opportunity.DealStage").objects
        found = stages.filter(pipeline_id=row["pipeline"], code=value)
    elif name in ("source", "lead_source"):
        sources = apps.get_model("leads.LeadSource").objects
        found = sources.filter(org_id=entry.org_id, key=value)
    else:
        return (
            str(dict(model._meta.get_field(name).flatchoices).get(value, value))
            if (isinstance(value, str))
            else value
        )
    return found.values_list("label", flat=True).first() or value


# ------------------------------------------------------------ reading it back

_LABELS = {
    ("cases.Case", "name"): "Subject",
    ("cases.Case", "case_type"): "Type",
    ("cases.Case", "closed_on"): "Close date",
    ("cases.Case", "parent"): "Parent ticket",
}
_LABELS_ANYWHERE = {"opportunity": "Deal", "case": "Ticket", "is_active": "Active"}


def describe(model, name, definitions) -> tuple[str, str]:
    """`(label, type)` of a field in the history. `definitions` holds the
    object's custom fields by key; one deleted since goes by its key."""
    if name.startswith(CUSTOM):
        key = name.removeprefix(CUSTOM)
        definition = definitions.get(key)
        if definition is None:
            return key.replace("_", " ").capitalize(), "text"
        kinds = {"date": "date", "number": "number", "checkbox": "boolean"}
        return definition.label, kinds.get(definition.field_type, "text")
    column = model._meta.get_field(name)
    label = (
        _LABELS.get((model._meta.label, name))
        or _LABELS_ANYWHERE.get(name)
        or str(column.verbose_name)
    )
    if column.many_to_many:
        kind = "list"
    elif isinstance(column, models.DateTimeField):
        kind = "datetime"
    elif isinstance(column, models.DateField):
        kind = "date"
    elif isinstance(column, models.BooleanField):
        kind = "boolean"
    elif isinstance(column, (models.DecimalField, models.IntegerField)):
        kind = "number"
    else:
        kind = "text"
    return label[:1].upper() + label[1:], kind


def connect():
    from common.object_registry import BUILT_IN

    for entry in BUILT_IN:
        if fields := BUILT_IN_FIELDS.get(entry.model_label):
            watch(entry.model, lambda record, key=entry.key: key, fields)

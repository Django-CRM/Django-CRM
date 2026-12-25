"""Calculated custom fields: what their formulas read, and keeping them right.

A `CustomFieldDefinition` with a `formula` is worked out by the server and
never typed in. The result is stored in the record's `custom_fields` under the
field's key and in its `field_type`, so lists, filters, rules and exports read
it like any other custom field.

It is worked out on every save. A queryset `update()` sends no signal, so one
that writes a column a formula may read calls `refresh` afterwards, or `queue`
when it writes many. `queue` is also how a new or changed formula reaches the
records that are already there.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from crum import get_current_request
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.signals import post_save, pre_save
from django.utils import timezone

from common.formulas import (
    CHECKBOX,
    DATE,
    FIELD_TYPES,
    NUMBER,
    TEXT,
    FormulaError,
    parse,
)
from common.history import BUILT_IN_FIELDS, describe
from common.object_registry import BUILT_IN, built_in_objects
from common.org_time import resolve_timezone_name

# What bounds the work of one save, with the limits in `common.formulas`.
MAX_PER_OBJECT = 20
# A longer list of choices (countries, currencies) helps nobody writing a formula.
MAX_CHOICES = 25

_CACHE_ATTR = "_calculated_fields"
# Set on the record before a save and taken after it.
_LOADED_ATTR = "_calculated_loaded"

# The objects with a change history list their fields there.
_COLUMNS = {
    **BUILT_IN_FIELDS,
    "projects.Project": (
        "name status billing_type currency budget_hours budget_amount hourly_rate "
        "start_date due_date description retainer_fee retainer_hours "
        "retainer_rollover retainer_overage_rate"
    ).split(),
    "invoices.Estimate": (
        "estimate_number title status client_name client_email client_phone "
        "client_city client_state client_postcode client_country subtotal "
        "discount_type discount_value discount_amount tax_rate tax_amount "
        "total_amount currency issue_date expiry_date deposit_percent notes terms"
    ).split(),
    "invoices.RecurringInvoice": (
        "title is_active client_name client_email frequency custom_days start_date "
        "end_date next_generation_date payment_terms auto_send currency subtotal "
        "discount_type discount_value tax_rate total_amount invoices_generated "
        "notes terms"
    ).split(),
}


def _kind(column):
    if column.name == "created_at":
        return DATE
    if isinstance(column, models.BooleanField):
        return CHECKBOX
    if isinstance(column, (models.DecimalField, models.IntegerField)):
        return NUMBER
    if isinstance(column, models.DateField) and not isinstance(
        column, models.DateTimeField
    ):
        return DATE
    if isinstance(column, (models.CharField, models.TextField)):
        return TEXT
    return None


def own_columns(model):
    """`{name: type}` of the record's own fields a formula may read."""
    found = {}
    for name in (*_COLUMNS[model._meta.label], "created_at"):
        column = model._meta.get_field(name)
        if not column.is_relation and (kind := _kind(column)):
            found[name] = kind
    return found


def _model_for(target):
    for entry in BUILT_IN:
        if entry.custom_field_target == target:
            return entry.model
    return None


def readable_types(model, definitions):
    """`{key: type}` a formula on `model` may read. The record's own field wins
    a shared key, so adding a custom field never changes what a formula means."""
    custom = {d.key: FIELD_TYPES[d.field_type] for d in definitions if not d.formula}
    return {**custom, **own_columns(model)}


def check(source, org, target):
    """`source` as a `Formula` on `target`. Raises `FormulaError`."""
    from common.models import CustomFieldDefinition

    model = _model_for(target)
    if model is None:
        raise FormulaError("Formulas are not available on this record type.")
    active = CustomFieldDefinition.objects.filter(
        org=org, target_model=target, is_active=True
    )
    return parse(source, readable_types(model, active))


def _row(target, key, label, kind, values):
    return {
        "target_model": target,
        "key": key,
        "label": label,
        "type": kind,
        "values": values if len(values) <= MAX_CHOICES else [],
    }


def readable_fields(org):
    """Every field a formula may read, for the editor: one row per field with
    its key, label, type and, for a choice, the values it is stored as."""
    from common.models import CustomFieldDefinition

    custom = {}
    for definition in CustomFieldDefinition.objects.filter(
        org=org, is_active=True, formula=""
    ):
        custom.setdefault(definition.target_model, []).append(definition)
    rows = []
    for entry in built_in_objects(org):
        model, target = entry.model, entry.custom_field_target
        own = own_columns(model)
        for name, kind in own.items():
            label = describe(model, name, {})[0]
            values = [str(v) for v, _ in model._meta.get_field(name).flatchoices if v]
            rows.append(_row(target, name, label[:1].upper() + label[1:], kind, values))
        for definition in custom.get(target, ()):
            if definition.key in own:
                continue
            options = definition.options if definition.field_type == "dropdown" else ()
            rows.append(
                _row(
                    target,
                    definition.key,
                    definition.label,
                    FIELD_TYPES[definition.field_type],
                    [option["value"] for option in options or ()],
                )
            )
    return rows


@dataclass(frozen=True)
class _Calculated:
    formulas: dict
    types: dict
    own: frozenset
    zone: ZoneInfo

    @property
    def used(self):
        """The record's own fields that some formula reads."""
        return set().union(*(f.fields for f in self.formulas.values() if f)) & self.own


def _load(org_id, model):
    from common.models import CustomFieldDefinition

    target = next(e.custom_field_target for e in BUILT_IN if e.model is model)
    definitions = CustomFieldDefinition.objects.filter(
        org_id=org_id, target_model=target
    )
    calculated = list(
        definitions.filter(is_active=True).exclude(formula="").select_related("org")
    )
    if not calculated:
        return None
    # A field turned off since still holds its values, so formulas still read it.
    types = readable_types(model, definitions)
    formulas = {}
    for definition in calculated:
        try:
            formulas[definition.key] = parse(definition.formula, types)
        except FormulaError:
            formulas[definition.key] = None
    try:
        zone = ZoneInfo(resolve_timezone_name(calculated[0].org))
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo(settings.TIME_ZONE)
    return _Calculated(formulas, types, frozenset(own_columns(model)), zone)


def _calculated(org_id, model):
    """The org's formulas on `model`, or None. Read once per request."""
    request = get_current_request()
    if request is None:
        return _load(org_id, model)
    cache = request.__dict__.setdefault(_CACHE_ATTR, {})
    if (org_id, model) not in cache:
        cache[org_id, model] = _load(org_id, model)
    return cache[org_id, model]


def _own_value(record, name, zone):
    column = record._meta.get_field(name)
    value = getattr(record, name)
    if name == "created_at":
        # Stamped by the save itself, after this first runs.
        return timezone.localtime(value or timezone.now(), zone).date()
    try:
        return column.to_python(value)
    except ValidationError:
        return None


def _read(kind, value):
    """A field's value as its type's formula value, None when blank."""
    if kind == CHECKBOX:
        return bool(value)
    if value is None or value == "":
        return None
    try:
        if kind == NUMBER:
            return Decimal(str(value))
        if kind == DATE:
            return value if isinstance(value, date) else date.fromisoformat(value)
    except (InvalidOperation, TypeError, ValueError):
        return None
    return str(value)


def _stored(value):
    if isinstance(value, Decimal):
        return float(value)
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def _worked_out(record, calculated):
    """The record's `custom_fields` with every formula worked out afresh."""
    custom = dict(record.custom_fields or {})
    wanted = set().union(*(f.fields for f in calculated.formulas.values() if f))
    values = {
        name: _read(
            calculated.types[name],
            _own_value(record, name, calculated.zone)
            if name in calculated.own
            else custom.get(name),
        )
        for name in wanted
    }
    for key, formula in calculated.formulas.items():
        result = formula.value(values) if formula else None
        if result is None:
            custom.pop(key, None)
        else:
            custom[key] = _stored(result)
    return custom


def refresh(model, pks, org_id) -> None:
    """Work out the formulas of these stored records again, writing only the
    ones that changed. No history, rule, webhook or `updated_at`: nobody
    changed the record."""
    calculated = _calculated(org_id, model)
    if calculated is None:
        return
    with transaction.atomic():
        rows = model._base_manager.filter(pk__in=list(pks), org_id=org_id)
        for record in rows.select_for_update(no_key=True).order_by("pk"):
            custom = _worked_out(record, calculated)
            if custom != (record.custom_fields or {}):
                model._base_manager.filter(pk=record.pk).update(custom_fields=custom)


def queue(org_id, target) -> None:
    """Work out every record of `target` in the background."""
    from common.tasks import recalculate_fields

    transaction.on_commit(lambda: recalculate_fields.delay(str(org_id), target))


def recalculate(org_id, target, batch=500) -> None:
    model = _model_for(target)
    if model is None or _load(org_id, model) is None:
        return
    after = None
    while True:
        rows = model._base_manager.filter(org_id=org_id).order_by("pk")
        if after is not None:
            rows = rows.filter(pk__gt=after)
        pks = list(rows.values_list("pk", flat=True)[:batch])
        if not pks:
            return
        refresh(model, pks, org_id)
        after = pks[-1]


def _before_save(sender, instance, raw=False, **kwargs):
    """Before the validation rules and automation look at the record."""
    if raw or not instance.org_id:
        return
    calculated = _calculated(instance.org_id, sender)
    setattr(instance, _LOADED_ATTR, calculated)
    if calculated is not None:
        instance.custom_fields = _worked_out(instance, calculated)


def _after_save(sender, instance, update_fields=None, **kwargs):
    """Catch what `_before_save` could not write or did not see: a save limited
    to other columns, and a column another receiver set while saving."""
    calculated = instance.__dict__.pop(_LOADED_ATTR, None)
    if calculated is None:
        return
    if update_fields is None or "custom_fields" in update_fields:
        if _worked_out(instance, calculated) == instance.custom_fields:
            return
    elif not calculated.used & set(update_fields):
        return
    # From the stored row: this copy of the custom fields may be out of date.
    refresh(sender, [instance.pk], instance.org_id)
    instance.custom_fields = sender._base_manager.values_list(
        "custom_fields", flat=True
    ).get(pk=instance.pk)


def connect():
    for entry in BUILT_IN:
        uid = f"calculated_{entry.key}"
        pre_save.connect(_before_save, sender=entry.model, dispatch_uid=f"{uid}_before")
        post_save.connect(_after_save, sender=entry.model, dispatch_uid=f"{uid}_after")

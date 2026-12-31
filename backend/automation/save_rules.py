"""Refusing a save that breaks one of the org's validation rules.

A rule describes a record that must not be saved: when its conditions hold for
the record as it is about to be stored, the save raises `RuleBroken`, which
answers a 400 with the rule's message on the field it names. The check runs
before the row is written, on every save made for a signed-in member or by an
automation rule, so forms, boards, bulk edits, imports and the API all meet it.

A create is checked against every rule. An update is checked only against the
rules reading a field it changes, so a record from before the rule existed can
still be edited. A save with nobody to show the message to (a web form, inbound
email, the portal, a scheduled job) is never refused, and neither is one inside
`without_rules`, such as a merge or sample data.

A rule reading a field the org no longer has is skipped, since nobody could
fill that field in to satisfy it.
"""

from contextlib import contextmanager
from contextvars import ContextVar

from crum import get_current_request
from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.db.models.signals import pre_save
from rest_framework.exceptions import ValidationError
from rest_framework.settings import api_settings
from rest_framework.views import exception_handler as drf_exception_handler

from automation.conditions import conditions_match
from automation.objects import CUSTOM_PREFIX, adapter_for
from common.object_registry import BUILT_IN

CODE = "validation_rule"
_CACHE_ATTR = "_validation_rules"

_keys = {}
_off = ContextVar("validation_rules_off", default=False)


class RuleBroken(ValidationError):
    """`detail` is `{field: [message]}`, a custom field's nested as its form's is."""


@contextmanager
def without_rules():
    """Check no validation rule inside the block."""
    token = _off.set(True)
    try:
        yield
    finally:
        _off.reset(token)


def exception_handler(exc, context):
    """DRF's handler, with a broken rule's sentence beside its fields."""
    response = drf_exception_handler(exc, context)
    if response is not None and isinstance(exc, RuleBroken):
        response.data = {
            "error": True,
            "code": CODE,
            "message": " ".join(messages(exc.detail)),
            "errors": exc.detail,
        }
    return response


def messages(errors):
    """The sentences in `{field: [message]}`, each once, in order."""
    found = []
    for value in errors.values():
        found += messages(value) if isinstance(value, dict) else map(str, value)
    return list(dict.fromkeys(found))


def enforced():
    """Whether this save is one a person or an automation rule is making."""
    if _off.get():
        return False
    from automation.engine import current_chain

    request = get_current_request()
    return current_chain() is not None or bool(getattr(request, "profile", None))


def _loaded(org_id, key):
    """The org's usable rules on `key` and the adapter that reads its records.

    Read once per request, so an import checks each row without a query.
    """
    request = get_current_request()
    cache = {} if request is None else request.__dict__.setdefault(_CACHE_ATTR, {})
    if (org_id, key) not in cache:
        cache[org_id, key] = _load(org_id, key)
    return cache[org_id, key]


def _load(org_id, key):
    from automation.models import ValidationRule

    rules = list(
        ValidationRule.objects.filter(
            org_id=org_id, object_key=key, is_active=True
        ).select_related("org")
    )
    if not rules:
        return [], None
    org = rules[0].org
    adapter = adapter_for(org, key)
    if adapter is None:
        return [], None
    known = {spec.key for spec in adapter.fields(org) if spec.type != "people"}
    return [r for r in rules if r.conditions and fields_of(r) <= known], adapter


def fields_of(rule):
    return {condition.get("field") for condition in rule.conditions}


def _tidy(record, names):
    """Put number and date columns set as text into their stored type, which is
    what the conditions compare. A bad value is left for the save to refuse."""
    for name in names:
        try:
            field = record._meta.get_field(name)
        except FieldDoesNotExist:
            continue
        value = getattr(record, field.attname)
        if isinstance(value, str) and isinstance(
            field, (models.DecimalField, models.IntegerField, models.DateField)
        ):
            try:
                setattr(record, field.attname, field.to_python(value or None))
            except Exception:
                continue


def broken(record) -> dict:
    """`{field: [message]}` for the rules saving `record` now would break."""
    key = _keys.get(type(record))
    if key is None or not record.org_id or not enforced():
        return {}
    rules, adapter = _loaded(record.org_id, key)
    if not rules:
        return {}
    names = set().union(*map(fields_of, rules))
    _tidy(record, names)
    after = {name: adapter.read(record, name) for name in names}
    stored = None
    if not record._state.adding:
        stored = type(record)._base_manager.filter(pk=record.pk).first()
    if stored is not None:
        before = {name: adapter.read(stored, name) for name in names}
        moved = {name for name in names if before[name] != after[name]}
        rules = [rule for rule in rules if fields_of(rule) & moved]
    errors = {}
    for rule in rules:
        if conditions_match(rule.match, rule.conditions, after, {}):
            _add(errors, rule)
    return errors


def _add(errors, rule):
    field = rule.field or api_settings.NON_FIELD_ERRORS_KEY
    if field.startswith(CUSTOM_PREFIX):
        errors = errors.setdefault("custom_fields", {})
        field = field[len(CUSTOM_PREFIX) :]
    errors.setdefault(field, []).append(rule.message)


def row_problem(model, org, values) -> tuple[str, str] | None:
    """The field and message refusing an import row that would store `values`,
    or None. Anything in `values` that is no column of `model` is ignored."""
    columns = {field.name for field in model._meta.concrete_fields}
    columns |= {field.attname for field in model._meta.concrete_fields}
    kept = {name: value for name, value in values.items() if name in columns}
    errors = broken(model(**{**kept, "org": org}))
    if not errors:
        return None
    return next(iter(errors)), " ".join(messages(errors))


def _before_save(sender, instance, raw=False, **kwargs):
    if raw:
        return
    errors = broken(instance)
    if errors:
        raise RuleBroken(errors)


def connect():
    for entry in BUILT_IN:
        if entry.automation is not None:
            _keys[entry.model] = entry.key
            pre_save.connect(
                _before_save,
                sender=entry.model,
                dispatch_uid=f"validation_rules_{entry.key}",
            )

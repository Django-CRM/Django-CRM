"""Lead scoring: the points of every scoring rule that holds for a lead, added up.

The score is worked out by the database each time leads are read, never stored,
so a changed rule, a new tag or a passing day shows at once and nothing has to
rescore anything. A rule reads the lead fields automation rules offer, except
people, plus tags and two ages in days.

A rule that no longer fits its org, such as one on a custom field that was
switched off, is skipped. With no rule left to count, `score` is null.
"""

from datetime import timedelta
from decimal import Decimal

from django.db.models import (
    BooleanField,
    Case,
    Exists,
    IntegerField,
    JSONField,
    OuterRef,
    Q,
    Value,
    When,
)
from django.db.models.fields.json import KeyTextTransform, KeyTransform
from django.db.models.lookups import Exact, GreaterThan, IContains, IsNull, LessThan
from django.utils import timezone

from automation.models import ANY, ScoringRule
from automation.objects import CUSTOM_PREFIX, Choice, FieldSpec, adapter_for
from automation.validation import RuleCheck
from common.models import Tags
from leads.models import Lead

DAYS = {
    "days_since_contact": ("Days since last contact", "last_contacted"),
    "days_since_created": ("Days since created", "created_at"),
}
WHOLE_NUMBERS = {"probability", *DAYS}
MAX_DAYS = 3650
# What `opportunity_amount` can hold.
MAX_NUMBER = Decimal(10) ** 10
MAX_TEXT = 200
_CACHE_ATTR = "_scoring_rules"
TEXT_LOOKUPS = {
    "exact": Exact,
    "icontains": IContains,
    "gt": GreaterThan,
    "lt": LessThan,
}


def scoring_fields(org) -> list[FieldSpec]:
    """What a scoring rule may read, or `[]` while leads are off for `org`."""
    adapter = adapter_for(org, "lead")
    if adapter is None:
        return []
    tags = tuple(
        Choice(str(pk), name)
        for pk, name in Tags.objects.filter(org=org, is_active=True)
        .order_by("name")
        .values_list("pk", "name")
    )
    return [
        *(spec for spec in adapter.fields(org) if spec.type != "people"),
        FieldSpec("tags", "Tags", "choice", tags),
        *(FieldSpec(key, label, "number") for key, (label, _) in DAYS.items()),
    ]


class ScoringCheck(RuleCheck):
    """`RuleCheck` for one org's scoring rules, reading the catalogue once.

    Stricter about values than other rules: these are compared by the database,
    where one it cannot hold would fail every read of the lead list.
    """

    def __init__(self, org):
        super().__init__(org)
        self.scoring_fields = {spec.key: spec for spec in scoring_fields(org)}

    def problems(self, data) -> dict[str, list[str]]:
        return self.scoring_rule(self.scoring_fields, data)

    def value_error(self, spec, value, *, setting=False):
        error = super().value_error(spec, value, setting=setting)
        if error:
            return error
        if spec.type == "text" and (len(value) > MAX_TEXT or "\x00" in value):
            return f"Enter text of at most {MAX_TEXT} characters."
        if spec.type == "number":
            number = Decimal(str(value))
            if spec.key in WHOLE_NUMBERS and number != number.to_integral_value():
                return "Enter a whole number."
            if spec.key in DAYS and not 0 <= number <= MAX_DAYS:
                return f"Enter a number of days from 0 to {MAX_DAYS}."
            if abs(number) >= MAX_NUMBER:
                return "Enter a smaller number."
        return None


def _usable_rules(org):
    """`(rule, Q)` for each switched-on rule that still fits `org`, read once
    for each loaded `org`, which is once per request."""
    if _CACHE_ATTR not in org.__dict__:
        org.__dict__[_CACHE_ATTR] = _load(org)
    return org.__dict__[_CACHE_ATTR]


def _load(org):
    rules = list(ScoringRule.objects.filter(org=org, is_active=True))
    if not rules:
        return []
    check = ScoringCheck(org)
    return [
        (rule, _holds(rule, check.scoring_fields))
        for rule in rules
        if not check.problems({"match": rule.match, "conditions": rule.conditions})
    ]


def scoring_on(org) -> bool:
    return bool(_usable_rules(org))


def with_score(queryset, org):
    """`queryset` of `org`'s leads, each with its `score`."""
    total = Value(None, output_field=IntegerField())
    rules = _usable_rules(org)
    if rules:
        total = Value(0)
        for rule, holds in rules:
            total = total + Case(
                When(holds, then=Value(rule.points)),
                default=Value(0),
                output_field=IntegerField(),
            )
    return queryset.annotate(score=total)


def scored_by(lead, org) -> list[dict]:
    """The name and points of each rule that holds for `org`'s `lead`."""
    rules = _usable_rules(org)
    if not rules:
        return []
    held = (
        Lead.objects.filter(pk=lead.pk, org=org)
        .order_by()
        .values_list(
            *(
                Case(
                    When(holds, then=Value(True)),
                    default=Value(False),
                    output_field=BooleanField(),
                )
                for _, holds in rules
            )
        )
        .first()
    )
    return [
        {"name": rule.name, "points": rule.points}
        for (rule, _), yes in zip(rules, held or (), strict=False)
        if yes
    ]


def _holds(rule, fields) -> Q:
    parts = [_condition(c, fields[c["field"]]) for c in rule.conditions]
    found = parts[0]
    for part in parts[1:]:
        found = found | part if rule.match == ANY else found & part
    return found


def _condition(condition, spec) -> Q:
    """The condition in SQL, with the meaning `automation.conditions` gives it."""
    op, value = condition["op"], condition.get("value")
    if spec.key == "tags":
        return _tagged(op, value)
    if spec.key in DAYS:
        return _aged(op, value, DAYS[spec.key][1])
    if spec.key.startswith(CUSTOM_PREFIX):
        return _custom(op, value, spec)
    column = "stage_id" if spec.key == "stage" else spec.key
    empty = Q(**{f"{column}__isnull": True})
    if spec.type in ("text", "choice") and spec.key != "stage":
        empty |= Q(**{column: ""})
    if spec.type == "number" and value is not None:
        value = Decimal(str(value))
    return _compare(op, value, lambda how, v: Q(**{f"{column}__{how}": v}), empty)


def _custom(op, value, spec) -> Q:
    key = spec.key[len(CUSTOM_PREFIX) :]
    text = KeyTextTransform(key, "custom_fields")
    empty = Q(IsNull(text, True)) | Q(Exact(text, Value("")))
    # Numbers and checkboxes are compared as JSON: a cast would fail the query
    # on a value left by an earlier field of the same key.
    stored = KeyTransform(key, "custom_fields", output_field=JSONField())
    if spec.type == "number" and value is not None:
        number = Decimal(str(value))
        whole = number == number.to_integral_value()
        value = int(number) if whole else float(number)
    if spec.type == "boolean":
        value = True

    def test(how, v):
        if spec.type in ("number", "boolean"):
            return Q(stored.get_lookup(how)(stored, v))
        return Q(TEXT_LOOKUPS[how](text, Value(v)))

    return _compare(op, value, test, empty)


def _compare(op, value, test, empty) -> Q:
    """`op` against `value`, where `test(lookup, value)` compares the field and
    `empty` is when it is unset.

    The negatives name `empty` because a comparison with NULL is never true,
    and neither is its opposite.
    """
    if op == "empty":
        return empty
    if op == "not_empty":
        return ~empty
    if op in ("true", "eq"):
        return test("exact", value)
    if op in ("false", "neq"):
        return empty | ~test("exact", value)
    if op in ("in", "not_in"):
        among = Q()
        for one in value:
            among |= test("exact", one)
        return among if op == "in" else empty | ~among
    if op == "contains":
        return test("icontains", value)
    if op == "not_contains":
        return empty | ~test("icontains", value)
    return ~empty & test(op, value)


def _tagged(op, value) -> Q:
    links = Lead.tags.through.objects.filter(lead_id=OuterRef("pk"))
    if op in ("empty", "not_empty"):
        has = Q(Exists(links))
        return has if op == "not_empty" else ~has
    ids = value if op in ("in", "not_in") else [value]
    has = Q(Exists(links.filter(tags_id__in=ids)))
    return has if op in ("eq", "in") else ~has


def _aged(op, value, column) -> Q:
    """`op` on the days from `column` to today, by comparing the day itself."""
    empty = Q(**{f"{column}__isnull": True})
    if op in ("empty", "not_empty"):
        return empty if op == "empty" else ~empty
    day = timezone.localdate() - timedelta(days=int(Decimal(str(value))))
    name = f"{column}__date" if column == "created_at" else column
    # More days ago is an earlier day.
    op = {"gt": "lt", "lt": "gt"}.get(op, op)
    return _compare(op, day, lambda how, v: Q(**{f"{name}__{how}": v}), empty)

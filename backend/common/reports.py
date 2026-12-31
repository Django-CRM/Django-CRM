"""Custom reports (#782): group one list's records and count or add them up.

**A report counts what its viewer's list shows.** The records come from the
list's own function (`common.saved_views.filtered_rows`) called with the person
looking, never with the report's author, so sharing a report shares a question
and not the author's answers.

**A record is added once per group.** The list's rows are reduced to a set of
ids first, so a join its filters made cannot repeat an amount. Grouping by
person or tag does put one record under each of its people or tags; the reply
says so (``overlapping``) and ``totals`` still holds each record once.

**Currencies are never added together.** A sum or an average has one row per
currency, as everywhere else (`common.money`).
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import (
    Avg,
    CharField,
    Count,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Cast, NullIf, TruncMonth
from rest_framework import serializers

from accounts.models import Account
from cases.models import Case
from common.models import Profile, SavedReport, Tags
from common.modules import module_label
from common.money import deal_currency, org_currency
from common.permissions import is_org_admin
from common.saved_views import (
    ACCOUNT_LIST,
    CONTACT_LIST,
    DEAL_LIST,
    INVOICE_LIST,
    LEAD_LIST,
    TICKET_LIST,
    FiltersField,
    SavedList,
    checked_filters,
    filtered_rows,
    saved_lists,
    unavailable_list_message,
)
from contacts.models import Contact
from invoices.models import Invoice
from leads.models import Lead
from leads.sources import source_labels
from leads.views.lead_views import lead_list_queryset
from opportunity.models import DealPipeline, DealStage, Opportunity

MAX_REPORTS = 100
MAX_ROWS = 500
MAX_GROUPS = 2


# ---------------------------------------------------------------- group fields


@dataclass(frozen=True)
class GroupField:
    """One thing to group by.

    ``expression(org)`` gives the value to group on, null for a record that has
    none. ``labels(org, model, values)`` maps the values found to what a person
    reads; a value it leaves out shows as itself. When ``ordered``, the mapping's
    order is the order the groups are shown in.
    """

    key: str
    label: str
    expression: Callable
    labels: Callable
    none_label: str = "None"
    ordered: bool = False
    overlapping: bool = False
    month: bool = False


def _text(field):
    return lambda org: NullIf(F(field), Value(""))


def _choice(key, label, field=None):
    field = field or key

    def labels(org, model, values):
        return {
            value: str(text)
            for value, text in model._meta.get_field(field).flatchoices
            if value in values
        }

    return GroupField(key, label, _text(field), labels, ordered=True)


def _country():
    def labels(org, model, values):
        return dict(model._meta.get_field("country").flatchoices)

    return GroupField("country", "Country", _text("country"), labels)


def _month(key, label, field):
    def labels(org, model, values):
        return {value: value.strftime("%b %Y") for value in sorted(values)}

    return GroupField(
        key,
        label,
        # In the active timezone, which a request sets to the org's.
        lambda org: TruncMonth(field),
        labels,
        none_label="No date",
        ordered=True,
        month=True,
    )


def _people(org, model, ids):
    """Names, with the email beside a name two of them share."""
    people = Profile.all_objects.filter(org=org, pk__in=ids).select_related("user")
    names = {p.pk: p.user.name or p.user.email for p in people}
    shown = list(names.values())
    return {
        p.pk: names[p.pk]
        if shown.count(names[p.pk]) == 1
        else f"{names[p.pk]} ({p.user.email})"
        for p in people
    }


def _named(related):
    return lambda org, model, ids: dict(
        related.objects.filter(org=org, pk__in=ids).values_list("pk", "name")
    )


def _source(field):
    return GroupField(
        "source", "Source", _text(field), lambda org, model, values: source_labels(org)
    )


def _stage_id(org):
    # A deal holds its stage's code, which two pipelines can both use.
    return Subquery(
        DealStage.objects.filter(
            org=org, pipeline=OuterRef("pipeline_id"), code=OuterRef("stage")
        ).values("pk")[:1]
    )


def _stages(org, model, ids):
    stages = list(
        DealStage.objects.filter(org=org, pk__in=ids)
        .select_related("pipeline")
        .order_by("-pipeline__is_default", "pipeline__name", "order", "label")
    )
    several = len({s.pipeline_id for s in stages}) > 1
    return {
        s.pk: f"{s.pipeline.name}: {s.label}" if several else s.label for s in stages
    }


PERSON = GroupField(
    "person",
    "Assigned to",
    lambda org: F("assigned_to"),
    _people,
    none_label="Nobody",
    overlapping=True,
)
TAG = GroupField(
    "tag",
    "Tag",
    lambda org: F("tags"),
    _named(Tags),
    none_label="No tag",
    overlapping=True,
)
ACCOUNT = GroupField(
    "account",
    "Account",
    lambda org: F("account_id"),
    _named(Account),
    none_label="No account",
)
CREATED = _month("created_month", "Month created", "created_at")
INDUSTRY = _choice("industry", "Industry")


# ---------------------------------------------------------------- the lists


@dataclass(frozen=True)
class ReportList:
    """A list a report can be made from: the saved-view list that supplies its
    records, what they can be grouped by, and the amounts that can be added up."""

    spec: SavedList
    model: type
    label: str
    group_fields: tuple[GroupField, ...]
    amounts: dict[str, str]
    module: str | None = None

    def title(self, org):
        return module_label(org, self.module) if self.module else self.label

    def group_field(self, key):
        return next((f for f in self.group_fields if f.key == key), None)


def _report_leads(profile, params):
    return lead_list_queryset(
        profile, params, converted=params.get("converted") == "true"
    )


# The leads list hides converted leads, so a report has to ask for them.
REPORT_LEADS = SavedList(
    LEAD_LIST.name, _report_leads, LEAD_LIST.params | {"converted"}
)

REPORT_LISTS = {
    entry.spec.name: entry
    for entry in (
        ReportList(
            REPORT_LEADS,
            Lead,
            "Leads",
            (
                PERSON,
                _choice("status", "Status"),
                _source("source"),
                _choice("rating", "Rating"),
                INDUSTRY,
                TAG,
                CREATED,
            ),
            {"opportunity_amount": "Expected amount"},
            module="leads",
        ),
        ReportList(
            CONTACT_LIST,
            Contact,
            "Contacts",
            (PERSON, ACCOUNT, _source("source"), _country(), TAG, CREATED),
            {},
        ),
        ReportList(
            ACCOUNT_LIST,
            Account,
            "Accounts",
            (PERSON, INDUSTRY, _country(), TAG, CREATED),
            {"annual_revenue": "Annual revenue"},
        ),
        ReportList(
            DEAL_LIST,
            Opportunity,
            "Deals",
            (
                PERSON,
                GroupField("stage", "Stage", _stage_id, _stages, ordered=True),
                GroupField(
                    "pipeline",
                    "Pipeline",
                    lambda org: F("pipeline_id"),
                    _named(DealPipeline),
                ),
                ACCOUNT,
                _source("lead_source"),
                _choice("type", "Type", "opportunity_type"),
                TAG,
                CREATED,
                _month("closed_month", "Close month", "closed_on"),
            ),
            {"amount": "Amount"},
            module="deals",
        ),
        ReportList(
            TICKET_LIST,
            Case,
            "Tickets",
            (
                PERSON,
                _choice("status", "Status"),
                _choice("priority", "Priority"),
                _choice("type", "Type", "case_type"),
                ACCOUNT,
                TAG,
                CREATED,
                _month("closed_month", "Month closed", "closed_on"),
            ),
            {},
            module="tickets",
        ),
        ReportList(
            INVOICE_LIST,
            Invoice,
            "Invoices",
            (
                PERSON,
                _choice("status", "Status"),
                ACCOUNT,
                _month("issued_month", "Month issued", "issue_date"),
                _month("due_month", "Month due", "due_date"),
                _month("paid_month", "Month paid", "paid_at"),
            ),
            {
                "total_amount": "Total",
                "amount_paid": "Amount paid",
                "amount_due": "Amount due",
            },
            module="invoices",
        ),
    )
}


def report_lists(org):
    """The lists ``org`` can report on: those of its lists we can group."""
    available = saved_lists(org)
    return {name: r for name, r in REPORT_LISTS.items() if name in available}


# ---------------------------------------------------------------- running one


@dataclass(frozen=True)
class Definition:
    """What to work out, saved or not."""

    module: str
    filters: dict
    group_by: list
    measure: str
    amount_field: str

    @classmethod
    def of(cls, report):
        return cls(
            report.module,
            report.filters,
            report.group_by,
            report.measure,
            report.amount_field,
        )


def _records(profile, source, filters) -> QuerySet:
    """The list's rows as a set of records, free of the list's own joins."""
    listed = filtered_rows(profile, source.spec, filters).order_by().values("pk")
    return source.model.objects.filter(org=profile.org, pk__in=listed).order_by()


def _shown(value):
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def _entry(row, counting):
    return {
        "currency": None if counting else row["report_currency"],
        "count": row["report_count"],
        "value": str(row["report_count"]) if counting else _shown(row["report_value"]),
    }


def _value_of(field, value):
    if value is None:
        return None
    return value.strftime("%Y-%m") if field.month else str(value)


def _positions(field, labels, rows, name, measure):
    """Where each group of ``field`` comes in the reply. Months and choices keep
    their own order; the rest put the biggest first. Several currencies cannot
    be compared, so then it is the most records first."""
    if field.ordered:
        order = {value: place for place, value in enumerate(labels)}
        return lambda value: (value is None, order.get(value, len(order)), str(value))
    single = len({row.get("report_currency") for row in rows}) == 1
    size = {}
    for row in rows:
        amount = row.get("report_value") if single else None
        amount = row["report_count"] if amount is None else amount
        seen = size.get(row[name])
        if seen is None:
            size[row[name]] = amount
        elif measure == "average":
            size[row[name]] = max(seen, amount)
        else:
            size[row[name]] = seen + amount
    return lambda value: (
        value is None,
        -size[value],
        str(labels.get(value, value)).casefold(),
    )


def run_report(profile, definition, every_group=False):
    """The figures ``profile`` sees for ``definition``, as the API returns them.

    ``every_group`` lifts the cap of `MAX_ROWS`, for the CSV.
    """
    org = profile.org
    source = REPORT_LISTS[definition.module]
    fields = [source.group_field(key) for key in definition.group_by]
    counting = definition.measure == "count"

    records = _records(profile, source, definition.filters)
    figures = {"report_count": Count("pk")}
    keys, without_amount = [], 0
    if not counting:
        amount = definition.amount_field
        without_amount = records.filter(**{f"{amount}__isnull": True}).count()
        records = records.filter(**{f"{amount}__isnull": False}).annotate(
            # Cast, or a column's own length limit clashes with the default's.
            report_currency=Cast(deal_currency(org), CharField())
        )
        keys = ["report_currency"]
        figures["report_value"] = (Sum if definition.measure == "sum" else Avg)(amount)

    if counting:
        totals = [{"report_count": records.count()}]
    else:
        totals = list(records.values(*keys).annotate(**figures).order_by(*keys)) or [
            {
                "report_currency": org_currency(org),
                "report_count": 0,
                "report_value": Decimal(0) if definition.measure == "sum" else None,
            }
        ]

    rows, truncated, labels = totals, False, []
    names = [f"report_group_{n}" for n in range(len(fields))]
    if fields:
        grouped = (
            records.annotate(
                **{
                    name: f.expression(org)
                    for name, f in zip(names, fields, strict=True)
                }
            )
            .values(*names, *keys)
            .annotate(**figures)
            # What a cut keeps: the latest months, else the biggest groups.
            .order_by(
                *[
                    F(name).desc(nulls_last=True)
                    for name, f in zip(names, fields, strict=True)
                    if f.month
                ],
                "-report_count" if counting else "-report_value",
                *names,
                *keys,
            )
        )
        if every_group:
            rows = list(grouped)
        else:
            rows = list(grouped[: MAX_ROWS + 1])
            truncated = len(rows) > MAX_ROWS
            rows = rows[:MAX_ROWS]
        positions = []
        for name, field in zip(names, fields, strict=True):
            values = {row[name] for row in rows} - {None}
            found = field.labels(org, source.model, values)
            labels.append(found)
            positions.append(_positions(field, found, rows, name, definition.measure))
        rows.sort(
            key=lambda row: (
                *[
                    place(row[name])
                    for name, place in zip(names, positions, strict=True)
                ],
                row.get("report_currency") or "",
            )
        )

    return {
        "groups": [{"key": f.key, "label": f.label} for f in fields],
        "measure": definition.measure,
        "measure_label": measure_label(source, definition),
        "rows": [
            {
                "groups": [
                    {
                        "value": _value_of(field, row[name]),
                        "label": field.none_label
                        if row[name] is None
                        else str(found.get(row[name], row[name])),
                    }
                    for name, field, found in zip(names, fields, labels, strict=True)
                ],
                **_entry(row, counting),
            }
            for row in rows
        ],
        "totals": [_entry(row, counting) for row in totals],
        "overlapping": any(f.overlapping for f in fields),
        "without_amount": without_amount,
        "truncated": truncated,
    }


def measure_label(source, definition):
    if definition.measure == "count":
        return "Count"
    kind = dict(SavedReport.MEASURES)[definition.measure]
    return f"{kind}: {source.amounts[definition.amount_field]}"


def csv_rows(result):
    """A result as CSV rows, the header first."""
    money = result["measure"] != "count"
    header = [group["label"] for group in result["groups"]]
    header += ["Currency", result["measure_label"]] if money else []
    yield [*header, "Records"]
    for row in result["rows"]:
        figures = [row["currency"], _number(row["value"])] if money else []
        yield [*[g["label"] for g in row["groups"]], *figures, row["count"]]


def _number(text):
    # A number, so the formula guard does not quote a negative amount.
    return None if text is None else Decimal(text)


# ---------------------------------------------------------------- serializers


class ReportDefinitionSerializer(serializers.ModelSerializer):
    """What a report works out, checked against its list."""

    filters = FiltersField(required=False)
    group_by = serializers.ListField(
        child=serializers.CharField(max_length=40), required=False
    )

    class Meta:
        model = SavedReport
        fields = (
            "module",
            "filters",
            "group_by",
            "measure",
            "amount_field",
            "display",
        )

    def validate(self, attrs):
        for field in ("org", "profile"):
            if field in self.initial_data:
                raise serializers.ValidationError({field: "This is set by the server."})
        report = self.instance
        if report is not None and attrs.get("module", report.module) != report.module:
            raise serializers.ValidationError(
                {"module": "A report cannot move to another list."}
            )
        profile = self.context["request"].profile
        module = attrs.get("module") or report.module
        source = report_lists(profile.org).get(module)
        if source is None:
            raise serializers.ValidationError(
                {"module": [unavailable_list_message(profile.org, module)]}
            )
        if "filters" in attrs:
            attrs["filters"] = checked_filters(profile, source.spec, attrs["filters"])

        def current(name):
            if name in attrs:
                return attrs[name]
            if report is not None:
                return getattr(report, name)
            default = SavedReport._meta.get_field(name).get_default()
            attrs[name] = default
            return default

        self._check_groups(source, current("group_by"), current("display"))
        self._check_measure(source, current("measure"), current("amount_field"))
        if current("display") == "pie" and current("measure") == "average":
            raise serializers.ValidationError(
                {
                    "measure": "A pie chart shows the parts of a total, "
                    "so it cannot show an average."
                }
            )
        return attrs

    def _check_groups(self, source, keys, display):
        known = [field.key for field in source.group_fields]
        for key in keys:
            if key not in known:
                raise serializers.ValidationError(
                    {
                        "group_by": f"This list cannot be grouped by {key}. "
                        f"Choose from: {', '.join(known)}."
                    }
                )
        if len(set(keys)) != len(keys):
            raise serializers.ValidationError(
                {"group_by": "Choose two different things to group by."}
            )
        if display == "number":
            if keys:
                raise serializers.ValidationError(
                    {"group_by": "A single number has nothing to group by."}
                )
        elif not 1 <= len(keys) <= MAX_GROUPS:
            raise serializers.ValidationError(
                {"group_by": "Choose one or two things to group by."}
            )
        elif display == "pie" and len(keys) > 1:
            raise serializers.ValidationError(
                {"group_by": "A pie chart is grouped by one thing."}
            )
        elif display == "line" and not source.group_field(keys[0]).month:
            raise serializers.ValidationError(
                {"group_by": "A line chart goes by month, so group by a month first."}
            )

    def _check_measure(self, source, measure, amount_field):
        if measure == "count":
            if amount_field:
                raise serializers.ValidationError(
                    {"amount_field": "A count does not take an amount."}
                )
        elif not source.amounts:
            raise serializers.ValidationError(
                {"measure": "This list has no amount to add up. Use count."}
            )
        elif amount_field not in source.amounts:
            raise serializers.ValidationError(
                {"amount_field": f"Choose one of: {', '.join(source.amounts)}."}
            )


class OwnedSerializer(serializers.Serializer):
    """Whose a report or a dashboard is. ``is_mine`` is who may change it,
    ``can_delete`` who may delete it: its owner, or an admin once it is shared.
    ``owner_name`` is blank when they have left."""

    owner_name = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    def get_owner_name(self, owned) -> str:
        if owned.profile is None:
            return ""
        user = owned.profile.user
        return user.name or user.email

    def get_is_mine(self, owned) -> bool:
        return owned.profile_id == self.context["request"].profile.id

    def get_can_delete(self, owned) -> bool:
        return may_delete(self.context["request"].profile, owned)


class SavedReportSerializer(OwnedSerializer, ReportDefinitionSerializer):
    """A saved report."""

    class Meta(ReportDefinitionSerializer.Meta):
        fields = (
            "id",
            "name",
            *ReportDefinitionSerializer.Meta.fields,
            "is_shared",
            "owner_name",
            "is_mine",
            "can_delete",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the report a name.")
        return value

    def validate(self, attrs):
        if self.instance is None:
            profile = self.context["request"].profile
            mine = SavedReport.objects.filter(org=profile.org, profile=profile)
            if mine.count() >= MAX_REPORTS:
                raise serializers.ValidationError(
                    f"You can save at most {MAX_REPORTS} reports."
                )
        return super().validate(attrs)


def may_delete(profile, owned):
    """Its owner, or an org admin. An admin only ever reaches a shared one."""
    return owned.profile_id == profile.id or is_org_admin(profile)


def readable(request, model):
    """The caller's own reports or dashboards, and the shared ones.

    The organization API key acts as some admin it did not choose, so it gets
    the shared ones only, never that person's private ones.
    """
    allowed = Q(is_shared=True)
    if not request.META.get("org_api_key_auth"):
        allowed |= Q(profile=request.profile)
    return model.objects.filter(allowed, org=request.profile.org).select_related(
        "profile__user"
    )


def readable_reports(request):
    """Those of them on lists the org has."""
    return readable(request, SavedReport).filter(
        module__in=list(report_lists(request.profile.org))
    )

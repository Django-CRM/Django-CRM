"""Import a spreadsheet through a module's own create serializer.

The companies and deals importers. Always column matching: any column names,
`.csv` or `.xlsx` (see `common.import_mapping`). A row that cannot become a
record, or whose name is taken, is skipped with its cells; a value that cannot
be used is left blank and counted.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from django.db import IntegrityError, transaction
from django.db.models.functions import Lower
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from automation.capture import suppress_rules
from automation.save_rules import row_problem
from common.custom_fields import validate_payload as validate_custom_fields_payload
from common.import_mapping import (
    SKIP_DUPLICATE,
    SKIP_ROW,
    MappedPreview,
    MappingError,
    SkippedRow,
    describe_columns,
    describe_fields,
    mapped_commit_schema,
    mapped_preview_schema,
    mapped_records,
    read_mapped_upload,
)
from common.models import Profile, Tags, Teams
from common.permissions import HasOrgContext, can_mass_import
from common.spreadsheet import SpreadsheetError
from common.throttles import ImportThrottle
from common.utils import COUNTRIES

MAX_ROWS = 5000
NOTHING = "Nothing in this file can be imported."
CONFLICT = (
    "Something was added at the same time that conflicts with this import. "
    "Check the file again, then import it."
)

# Columns that name people, teams and tags rather than a field of the record.
PEOPLE_FIELDS = (
    ("assigned_emails", "Assigned to (emails)", False),
    ("team_names", "Teams", False),
    ("tags", "Tags", False),
)

_COUNTRY = {str(label).lower(): code for code, label in COUNTRIES} | {
    code.lower(): code for code, _label in COUNTRIES
}


def split_multi(raw):
    return [part.strip() for part in (raw or "").split(";") if part.strip()]


def choice_map(model, name):
    """A choice field's values by lowercase value and label."""
    return {
        str(text).lower(): value
        for value, label in model._meta.get_field(name).choices
        for text in (value, label)
    }


def number(raw):
    """`"$1,250.50"`, `"1.250,50 €"` and `"20%"` as a plain number's text.

    Anything else comes back as it was, for the serializer to refuse. A lone
    comma is a decimal mark unless three digits follow it.
    """
    text = re.sub(r"[\s\u00a0']", "", raw)
    text = re.sub(r"^(-?)[^\d.,-]{1,4}|[^\d.,]{1,4}$", r"\1", text)
    if not re.fullmatch(r"-?[\d.,]*\d", text):
        return raw
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif text.count(",") > 1 or re.fullmatch(r"-?\d{1,3},\d{3}", text):
        text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    return text


_SLASHED = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")
_WRITTEN = ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d-%b-%Y", "%Y/%m/%d")


def date_reader(values):
    """A function reading a column's dates as `YYYY-MM-DD`.

    `03/04/2026` is April in one country and March in another, so the column
    decides: one value that can only be read one way settles the rest. When
    none does, such a date is returned as it was, for the serializer to
    refuse, rather than guessed.
    """
    pairs = [
        (int(m[1]), int(m[2])) for m in (_SLASHED.match(v.strip()) for v in values) if m
    ]
    day_first = any(a > 12 for a, _b in pairs)
    month_first = any(b > 12 for _a, b in pairs)

    def read(raw):
        text = raw.strip()
        if re.match(r"\d{4}-\d{2}-\d{2}", text):
            return text[:10]
        if m := _SLASHED.match(text):
            a, b, year = int(m[1]), int(m[2]), m[3]
            if a != b and day_first == month_first:
                return raw
            day, month = (a, b) if day_first else (b, a)
            return f"{year}-{month:02}-{day:02}"
        plain = " ".join(text.replace(",", " ").split())
        for pattern in _WRITTEN:
            try:
                return datetime.strptime(plain, pattern).date().isoformat()
            except ValueError:
                continue
        return raw

    return read


@dataclass
class ImportRow:
    row: int
    serializer: serializers.ModelSerializer
    assigned_ids: list = field(default_factory=list)
    team_ids: list = field(default_factory=list)
    tag_names: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)

    def to_dict(self):
        return {"row": self.row, **self.summary}


class RecordImport:
    """One upload. A subclass names its model, serializer and columns."""

    model = None
    serializer_class = None
    fields = ()
    synonyms = {}
    # Fields read as numbers, and as dates.
    numbers = ()
    dates = ()
    required = "name"
    required_message = "A name is required"
    taken_message = ""
    custom_fields_entity = ""

    def __init__(self, request):
        self.request = request
        self.profile = request.profile
        self.org = request.profile.org

    # What a subclass may change

    def prepare(self, records):
        """Look up what the whole file names, once."""

    def clean(self, data, record, problems):
        """Turn a row's text into serializer input, in place. Returns what the
        commit needs besides it. A value it cannot use goes in `problems`."""
        return {}

    def summarize(self, data, extra):
        """The columns the preview shows for a row that will be imported."""
        raise NotImplementedError

    def created(self, record, row):
        """Finish one record after it is saved."""

    # Reading

    def preview(self, table, mapping):
        _, missing = validate_custom_fields_payload(
            self.custom_fields_entity, {}, self.org
        )
        if missing:
            # The create API refuses a record without them, and a file has no
            # way to supply one, so an import would be a way around it.
            raise SpreadsheetError(
                "Your organization requires custom fields that an import "
                f"cannot fill in: {', '.join(sorted(missing))}"
            )
        records = mapped_records(table, mapping)
        self._references([record for _row, record, _cells in records])
        self.prepare([record for _row, record, _cells in records])

        valid, skipped, dropped = [], [], Counter()
        seen = {}
        for number_, record, cells in records:
            name = record.get("name", "")
            if not name:
                skipped.append(
                    SkippedRow(
                        number_, self.required, self.required_message, cells, SKIP_ROW
                    )
                )
                continue
            key = name.lower()
            if key in seen or key in self.taken:
                message = (
                    f"Same name as row {seen[key]} in this file"
                    if key in seen
                    else self.taken_message
                )
                skipped.append(
                    SkippedRow(number_, "name", message, cells, SKIP_DUPLICATE)
                )
                continue
            row, bad, refused = self._read(number_, record)
            if refused:
                skipped.append(SkippedRow(number_, *refused, cells, SKIP_ROW))
                continue
            dropped.update(bad)
            seen[key] = number_
            valid.append(row)
        return MappedPreview(
            columns=describe_columns(table, mapping),
            fields=describe_fields(self.fields),
            valid=valid,
            skipped=skipped,
            dropped=dropped,
        )

    def _read(self, number_, record):
        """(row, the fields left blank, None), or (None, _, (field, message))."""
        kept, bad = dict(record), set()
        for _attempt in range(2):
            row, problems = self._build(number_, kept)
            if not problems:
                break
            # Leave the bad values blank and try once more. A problem with a
            # field the row does not have, or its name, cannot be left out.
            bad |= problems.keys() & kept.keys() - {self.required}
            kept = {k: v for k, v in record.items() if k not in bad}
        if problems:
            return None, bad, next(iter(problems.items()))
        refused = row_problem(self.model, self.org, row.serializer.validated_data)
        return row, bad, refused

    def _build(self, number_, record):
        problems = {}
        names = self.serializer_class.Meta.fields
        data = {k: v for k, v in record.items() if k in names}
        for name in self.numbers:
            if name in data:
                data[name] = number(data[name])
        for name in self.dates:
            if name in data:
                data[name] = self._dates[name](data[name])
        if "country" in data:
            data["country"] = _COUNTRY.get(data["country"].lower(), data["country"])
        if "currency" in data:
            data["currency"] = data["currency"].upper()
        extra = self.clean(data, record, problems)
        serializer = self.serializer_class(
            data=data, request_obj=self.request, context={"request": self.request}
        )
        if not serializer.is_valid():
            for name, messages in serializer.errors.items():
                problems.setdefault(name, " ".join(str(m) for m in messages))
        row = ImportRow(number_, serializer, extra=extra)
        for email in split_multi(record.get("assigned_emails")):
            self._add(
                row.assigned_ids, self._people, email, "assigned_emails", problems
            )
        for team in split_multi(record.get("team_names")):
            self._add(row.team_ids, self._teams, team, "team_names", problems)
        for tag in split_multi(record.get("tags")):
            problem = Tags.name_error(tag) or self._archived.get(Tags.slug_for(tag))
            if problem:
                problems.setdefault("tags", problem)
            else:
                row.tag_names.append(tag)
        if not problems:
            row.summary = self.summarize(serializer.validated_data, extra)
        return row, problems

    @staticmethod
    def _add(ids, known, name, field_name, problems):
        pk = known.get(name.lower())
        if pk is None:
            problems.setdefault(field_name, "Nobody here has that name")
        elif pk not in ids:
            ids.append(pk)

    def _references(self, records):
        def named(column):
            return {n.lower() for r in records for n in split_multi(r.get(column))}

        def found(queryset, column, names):
            rows = queryset.annotate(key=Lower(column)).filter(key__in=names)
            return dict(rows.values_list("key", "id")) if names else {}

        names = {r["name"].lower() for r in records if r.get("name")}
        self.taken = set(
            self.model.objects.filter(org=self.org)
            .annotate(key=Lower("name"))
            .filter(key__in=names)
            .values_list("key", flat=True)
        )
        self._people = found(
            Profile.objects.filter(org=self.org, is_active=True),
            "user__email",
            named("assigned_emails"),
        )
        self._teams = found(
            Teams.objects.filter(org=self.org), "name", named("team_names")
        )
        self._archived = Tags.archived_errors(
            self.org, {t for r in records for t in split_multi(r.get("tags"))}
        )
        self._dates = {
            name: date_reader([r[name] for r in records if r.get(name)])
            for name in self.dates
        }

    # Writing

    def commit(self, table, mapping):
        preview = self.preview(table, mapping)
        report = preview.to_dict()
        if not preview.valid:
            return {
                "error": True,
                "message": NOTHING,
                "skipped": report["skipped"],
                "created": 0,
            }
        try:
            ids = self._save(preview.valid)
        except IntegrityError:
            return {"error": True, "message": CONFLICT, "created": 0}
        return {
            "error": False,
            "created": len(ids),
            "ids": ids,
            "skipped": report["skipped"],
            "dropped": report["dropped"],
        }

    @suppress_rules()
    @transaction.atomic
    def _save(self, rows):
        ids, tags = [], {}
        for row in rows:
            record = row.serializer.save(
                org=self.org, created_by=self.profile.user, **self.saved_with(row)
            )
            if row.assigned_ids:
                record.assigned_to.add(*row.assigned_ids)
            if row.team_ids:
                record.teams.add(*row.team_ids)
            for name in row.tag_names:
                slug = Tags.slug_for(name)
                if slug not in tags:
                    tags[slug], _ = Tags.objects.get_or_create(
                        slug=slug, org=self.org, defaults={"name": name}
                    )
            if row.tag_names:
                record.tags.add(*(tags[Tags.slug_for(name)] for name in row.tag_names))
            self.created(record, row)
            ids.append(str(record.id))
        return ids

    def saved_with(self, row):
        """Extra values to save the record with."""
        return {}


_REQUEST = {
    "file": serializers.FileField(),
    "mapping": serializers.CharField(
        help_text='"auto" to guess, or JSON of column index to field name.',
    ),
}


def import_views(importer, name, tag, columns):
    """The preview and commit views of one importer.

    `columns` are the names `summarize` returns, for the API schema.
    """

    class _ImportView(APIView):
        permission_classes = (IsAuthenticated, HasOrgContext)
        throttle_classes = (ImportThrottle,)
        parser_classes = (MultiPartParser,)

        def read(self, request):
            """Return (importer, table, mapping), or an error response."""
            if not can_mass_import(request.profile):
                return Response(
                    {"error": True, "message": "Permission denied"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if "mapping" not in request.data:
                raise MappingError("Send which column is which in `mapping`.")
            table, mapping = read_mapped_upload(
                request,
                MAX_ROWS,
                importer.synonyms,
                {field_name for field_name, _label, _required in importer.fields},
            )
            return importer(request), table, mapping

        def answer(self, request, act):
            try:
                read = self.read(request)
                return read if isinstance(read, Response) else act(*read)
            except (SpreadsheetError, MappingError) as exc:
                return Response(
                    {"error": True, "message": str(exc)},
                    status=status.HTTP_400_BAD_REQUEST,
                )

    rows = inline_serializer(
        name=f"{name}ImportRow",
        fields={
            "row": serializers.IntegerField(),
            **{column: serializers.CharField(allow_null=True) for column in columns},
        },
        many=True,
    )

    class PreviewView(_ImportView):
        @extend_schema(
            tags=[tag],
            operation_id=f"{name.lower()}_import_preview",
            request=inline_serializer(name=f"{name}ImportPreview", fields=_REQUEST),
            responses={
                200: mapped_preview_schema(f"{name}ImportPreviewResponse", rows)
            },
        )
        def post(self, request):
            """Check a file without writing anything."""
            return self.answer(
                request,
                lambda run, table, mapping: Response(
                    run.preview(table, mapping).to_dict()
                ),
            )

    class CommitView(_ImportView):
        @extend_schema(
            tags=[tag],
            operation_id=f"{name.lower()}_import_commit",
            request=inline_serializer(name=f"{name}ImportCommit", fields=_REQUEST),
            responses={200: mapped_commit_schema(f"{name}ImportCommitResponse")},
        )
        def post(self, request):
            """Create every row that can be imported."""

            def act(run, table, mapping):
                result = run.commit(table, mapping)
                return Response(result, status=400 if result["error"] else 200)

            return self.answer(request, act)

    return PreviewView, CommitView

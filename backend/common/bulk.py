"""Editing and deleting many records in one request.

Each record goes through the module's own single edit or delete, in its own
savepoint, so every check, email, history row, webhook and automation rule is
the one a single change has. A record the caller may not open is left out of
the reply exactly as a missing id is.

Tickets keep their own endpoints (`cases.bulk_views`): a ticket is hidden
rather than deleted, and closing one can need approval.
"""

import uuid

from django.db import transaction
from drf_spectacular.utils import (
    extend_schema,
    extend_schema_field,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from automation.save_rules import RuleBroken
from common import recycle_bin
from common.models import Profile, Tags, Teams
from common.permissions import HasOrgContext

# A batch runs the full single write for every record it matches, so its
# length is the request's cost: uncapped, it could hold a worker for minutes.
MAX_BULK_IDS = 200

# How many ids `BulkMatchingIdsView` answers with, which a client then sends
# back in batches of `MAX_BULK_IDS`.
MAX_MATCHING_IDS = 2000


def valid_ids(raw):
    """The well-formed UUIDs in a client-supplied `ids` list, each once.

    A malformed id names no record, so it is dropped like a missing one
    instead of failing the batch.
    """
    ids = {}
    for value in raw if isinstance(raw, (list, tuple)) else []:
        try:
            ids[str(uuid.UUID(str(value)))] = None
        except (ValueError, TypeError, AttributeError):
            continue
    return list(ids)


@extend_schema_field(
    {
        "oneOf": [
            {"type": "string"},
            {"type": "array", "items": {"type": "string"}},
            {"type": "object", "additionalProperties": {}},
        ]
    }
)
class BulkDetailField(serializers.JSONField):
    """Schema only: why a record was refused, as a message, a list of them, or
    the field errors of an `invalid` record."""


class BulkOutcomeSerializer(serializers.Serializer):
    """Schema only: one record's row in a bulk reply. `status` is `updated`,
    `deleted`, `no_access`, `invalid` or `blocked`; the last two carry a
    `detail`."""

    id = serializers.CharField()
    status = serializers.CharField()
    detail = BulkDetailField(required=False)


class BulkUpdateResultSerializer(serializers.Serializer):
    error = serializers.BooleanField()
    updated = serializers.IntegerField()
    results = BulkOutcomeSerializer(many=True)


class BulkDeleteResultSerializer(serializers.Serializer):
    error = serializers.BooleanField()
    deleted = serializers.IntegerField()
    results = BulkOutcomeSerializer(many=True)


class BulkMatchingIdsSerializer(serializers.Serializer):
    """Schema only: `count` is every match, even when `ids` stops short of it."""

    count = serializers.IntegerField()
    ids = serializers.ListField(child=serializers.UUIDField())


class BulkIdsSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.CharField(), max_length=MAX_BULK_IDS)

    def validate_ids(self, value):
        ids = valid_ids(value)
        if not ids:
            raise serializers.ValidationError("Select at least one record.")
        return ids


def _id_list():
    return serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=False
    )


class BulkFieldsSerializer(serializers.Serializer):
    """What one bulk edit may change on every module.

    `assigned_to` replaces the assignees; tags and teams are added to, or
    removed from, what each record has. An id that is not the org's refuses
    the batch: skipping it would leave every selected record with no owner.
    """

    assigned_to = _id_list()
    add_tags = _id_list()
    remove_tags = _id_list()
    add_teams = _id_list()

    def to_internal_value(self, data):
        if isinstance(data, dict):
            unknown = sorted(str(key) for key in set(data) - set(self.fields))
            if unknown:
                message = f"These cannot be changed in bulk: {', '.join(unknown)}."
                raise serializers.ValidationError({"non_field_errors": [message]})
        return super().to_internal_value(data)

    def _in_org(self, queryset, ids, message):
        found = list(queryset.filter(org=self.context["org"], id__in=ids))
        if len(found) != len(set(ids)):
            raise serializers.ValidationError(message)
        return found

    def validate_assigned_to(self, ids):
        people = Profile.objects.filter(is_active=True)
        return self._in_org(people, ids, "No such active member.")

    def validate_add_tags(self, ids):
        return self._in_org(Tags.objects.filter(is_active=True), ids, "No such tag.")

    def validate_remove_tags(self, ids):
        return self._in_org(Tags.objects.all(), ids, "No such tag.")

    def validate_add_teams(self, ids):
        return self._in_org(Teams.objects.all(), ids, "No such team.")

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Choose something to change.")
        return attrs


def _refused(errors):
    """The 400 for the whole batch: the first error as one sentence."""
    while isinstance(errors, (dict, list)) and errors:
        errors = next(iter(errors.values())) if isinstance(errors, dict) else errors[0]
    return Response(
        {"error": True, "errors": str(errors)}, status=status.HTTP_400_BAD_REQUEST
    )


def bulk_update_schema(tag, name, fields_serializer):
    """`extend_schema` for a module's bulk edit. `name` is the plural in the
    schema's type names, `Leads` for `BulkUpdateLeads`."""
    return extend_schema(
        tags=[tag],
        request=inline_serializer(
            name=f"BulkUpdate{name}",
            fields={
                "ids": serializers.ListField(
                    child=serializers.CharField(), max_length=MAX_BULK_IDS
                ),
                "fields": fields_serializer(),
            },
        ),
        responses={200: BulkUpdateResultSerializer},
    )


def bulk_delete_schema(tag):
    return extend_schema(
        tags=[tag],
        request=BulkIdsSerializer,
        responses={200: BulkDeleteResultSerializer},
    )


def bulk_matching_ids_schema(tag, parameters=()):
    """`parameters` are the list's own, minus its paging."""
    return extend_schema(
        tags=[tag],
        parameters=[p for p in parameters if p.name not in ("limit", "offset")],
        responses={200: BulkMatchingIdsSerializer},
    )


class BulkMatchingIdsView(APIView):
    """The ids a list's filters match, for selecting more than one page of it.

    It only reads: each batch sent back is checked record by record, so an id
    that stopped being the caller's to change is refused there.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    # The function the module's list builds its queryset with.
    matching = None

    def get(self, request):
        listed = self.matching(request.profile, request.query_params)
        # By pk in a plain query: a filter's joins can repeat a record.
        records = listed.model.objects.filter(
            org=request.profile.org, pk__in=listed.order_by().values("pk")
        )
        ids = records.order_by("-created_at", "-pk").values_list("pk", flat=True)
        return Response({"count": records.count(), "ids": list(ids[:MAX_MATCHING_IDS])})


class _BulkView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    # The module's read rule, `visible_leads_qs` and its like.
    visible = None

    def records(self, ids):
        """The selected records the caller may open, in no given order. The
        read rules can join, so they pick ids for a plain query."""
        picked = self.visible(self.request.profile).filter(pk__in=ids)
        return picked.model.objects.filter(
            org=self.request.profile.org, pk__in=picked.values("pk")
        )


class BulkUpdateView(_BulkView):
    """Opening a record is what lets a caller edit it on these modules, so the
    read rule is the only access check."""

    fields_serializer = BulkFieldsSerializer
    # The module's single edit, `update_lead` and its like.
    update = None

    def post(self, request):
        selection = BulkIdsSerializer(data=request.data)
        if not selection.is_valid():
            return _refused(selection.errors)
        fields = self.fields_serializer(
            data=request.data.get("fields") or {}, context={"org": request.profile.org}
        )
        if not fields.is_valid():
            return _refused(fields.errors)

        data = dict(fields.validated_data)
        add_tags = data.pop("add_tags", ())
        remove_tags = data.pop("remove_tags", ())
        add_teams = data.pop("add_teams", ())
        if "assigned_to" in data:
            data["assigned_to"] = [str(person.pk) for person in data["assigned_to"]]

        results = []
        updated = 0
        for record in self.records(selection.validated_data["ids"]):
            try:
                with transaction.atomic():
                    errors = self.update(request, record, data)
                    if errors is None:
                        # Not through `data`, whose `tags` and `teams` replace.
                        record.tags.remove(*remove_tags)
                        record.tags.add(*add_tags)
                        record.teams.add(*add_teams)
            except RuleBroken as exc:
                errors = exc.detail
            row = {"id": str(record.pk), "status": "updated"}
            if errors is None:
                updated += 1
            else:
                row.update(status="invalid", detail=errors)
            results.append(row)
        return Response({"error": False, "updated": updated, "results": results})


def _delete(record):
    recycle_bin.delete(record)


class BulkDeleteView(_BulkView):
    may_delete = None
    # Deletes one record, or answers why it cannot be.
    remove = staticmethod(_delete)

    def post(self, request):
        selection = BulkIdsSerializer(data=request.data)
        if not selection.is_valid():
            return _refused(selection.errors)
        results = []
        deleted = 0
        for record in self.records(selection.validated_data["ids"]):
            # Read first: deleting clears the instance's pk.
            row = {"id": str(record.pk), "status": "deleted"}
            if not self.may_delete(request.profile, record):
                row["status"] = "no_access"
            else:
                try:
                    with transaction.atomic():
                        refusal = self.remove(record)
                except PermissionDenied as exc:
                    refusal = {"errors": str(exc.detail)}
                if refusal:
                    row.update(status="blocked", detail=refusal["errors"])
                else:
                    deleted += 1
            results.append(row)
        return Response({"error": False, "deleted": deleted, "results": results})

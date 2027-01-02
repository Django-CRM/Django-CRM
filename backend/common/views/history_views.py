"""``GET /api/activities/history/<object>/<id>/``: a record's change history."""

from collections import defaultdict

from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common import history
from common.models import CustomFieldDefinition, RecordChange
from common.modules import model_module, module_is_available
from common.object_registry import object_for_key
from common.permissions import HasOrgContext, is_org_admin
from common.token_access import require_token_scopes, resource_of

PAGE = 20
# How far back the list of fields to filter by looks.
FIELDS_FROM = 500
# Far past any real history, and small enough for the database to take.
MAX_OFFSET = 1_000_000
HIDDEN = "A record you cannot open"


class HistoryFieldSerializer(serializers.Serializer):
    field = serializers.CharField()
    label = serializers.CharField()


class HistoryChangeSerializer(HistoryFieldSerializer):
    type = serializers.ChoiceField(
        ["text", "number", "date", "datetime", "boolean", "list"]
    )
    old = serializers.JSONField(allow_null=True)
    new = serializers.JSONField(allow_null=True)


class HistoryEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    actor = serializers.CharField(
        allow_null=True, help_text="The member's name; null for the system"
    )
    source = serializers.ChoiceField(RecordChange.SOURCES)
    source_name = serializers.CharField(help_text="The rule's name, else empty")
    changes = HistoryChangeSerializer(many=True)


class RecordHistoryView(APIView):
    """Who changed which field, newest first. Whoever may open the record may
    read it. A link to a record of an off module is left out, and one to a
    record the reader may not open goes without its name."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["activities"],
        operation_id="activities_history_list",
        parameters=[
            OpenApiParameter(
                "field", OpenApiTypes.STR, description="Only changes of this field"
            ),
            OpenApiParameter(
                "offset", OpenApiTypes.INT, description="The `next` of the last page"
            ),
        ],
        responses={
            200: inline_serializer(
                name="RecordHistoryResponse",
                fields={
                    "results": HistoryEntrySerializer(many=True),
                    "next": serializers.IntegerField(
                        allow_null=True, help_text="Offset of the next page"
                    ),
                    "fields": HistoryFieldSerializer(many=True),
                },
            )
        },
    )
    def get(self, request, object_key, pk):
        org = request.profile.org
        entry = object_for_key(org, object_key)
        tracked = entry and history.tracked_fields(entry.model)
        if not tracked:
            raise Http404("No such record.")
        require_token_scopes(f"{resource_of(object_key)}:read")
        if not entry.readable(request.profile).filter(pk=pk, org=org).exists():
            raise Http404("No such record.")

        definitions = {
            row.key: row
            for row in CustomFieldDefinition.objects.filter(
                org=org, target_model=entry.custom_field_target
            )
        }
        order = {
            name: i for i, name in enumerate((*tracked.columns, *tracked.relations))
        }

        def shown(name):
            if name.startswith(history.CUSTOM):
                return True
            if name not in order:
                return False
            target = entry.model._meta.get_field(name).related_model
            module = target and model_module(target._meta.label)
            return not module or module_is_available(org, module)

        def described(names):
            """`[(name, label, type)]` in the order the object lists them."""
            found = [
                (name, *history.describe(entry.model, name, definitions))
                for name in names
                if shown(name)
            ]
            return sorted(found, key=lambda f: (order.get(f[0], len(order)), f[1]))

        rows = RecordChange.objects.filter(
            org=org, object_key=object_key, record_id=pk
        ).order_by("-created_at", "pk")
        used = {
            name
            for changes in rows.values_list("changes", flat=True)[:FIELDS_FROM]
            for name in changes
        }
        if field := request.query_params.get("field"):
            known = shown(field) and "\x00" not in field
            rows = rows.filter(changes__has_key=field) if known else rows.none()
        try:
            offset = int(request.query_params.get("offset", 0))
        except ValueError:
            offset = 0
        offset = min(max(offset, 0), MAX_OFFSET)
        page = list(rows.select_related("actor__user")[offset : offset + PAGE + 1])

        redact = self._redactor(request.profile, entry.model, page)
        results = []
        for row in page[:PAGE]:
            changes = [
                {
                    "field": name,
                    "label": label,
                    "type": kind,
                    **redact(name, row.changes[name]),
                    **self._option_labels(definitions, name, row.changes[name]),
                }
                for name, label, kind in described(row.changes)
            ]
            if changes:
                user = row.actor and row.actor.user
                results.append(
                    {
                        "id": row.pk,
                        "created_at": row.created_at,
                        "actor": user and (user.name or user.email),
                        "source": row.source,
                        "source_name": row.source_name,
                        "changes": changes,
                    }
                )
        return Response(
            {
                "results": HistoryEntrySerializer(results, many=True).data,
                "next": offset + PAGE if len(page) > PAGE else None,
                "fields": [
                    {"field": name, "label": label}
                    for name, label, _ in described(used)
                ],
            }
        )

    @staticmethod
    def _redactor(profile, model, page):
        """`redact(field, change)`: the change's old and new value, a linked
        record the reader may not open being `HIDDEN`. Changes written before
        1.83.1 kept no ids, so only an admin, who may open them all, gets those."""
        sees_all = is_org_admin(profile)
        linked = defaultdict(set)
        for row in () if sees_all else page:
            for name, change in row.changes.items():
                if target := history.linked_object(model, name):
                    for side in ("old_ids", "new_ids"):
                        linked[target].update(change.get(side, ()))
        readable = {
            str(pk)
            for target, ids in linked.items()
            for pk in target.readable(profile)
            .filter(pk__in=ids, org=profile.org)
            .values_list("pk", flat=True)
        }

        def side(change, which):
            value = change[which]
            if value is None:
                return None
            names = value if isinstance(value, list) else [value]
            ids = change.get(f"{which}_ids") or [None] * len(names)
            kept = [name for name, pk in zip(names, ids, strict=True) if pk in readable]
            if len(kept) < len(names):
                kept.append(HIDDEN)
            return kept if isinstance(value, list) else kept[0]

        def redact(name, change):
            if sees_all or not history.linked_object(model, name):
                return {"old": change["old"], "new": change["new"]}
            return {"old": side(change, "old"), "new": side(change, "new")}

        return redact

    @staticmethod
    def _option_labels(definitions, name, change):
        """A dropdown's values as its options call them now."""
        definition = definitions.get(name.removeprefix(history.CUSTOM))
        if not name.startswith(history.CUSTOM) or not (
            definition and definition.options
        ):
            return {}
        labels = {str(o["value"]): o["label"] for o in definition.options}
        return {
            side: labels.get(str(change[side]), change[side])
            for side in ("old", "new")
            if change[side] is not None
        }

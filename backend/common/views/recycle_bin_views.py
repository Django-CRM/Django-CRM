"""``/api/recycle-bin/``: see `common.recycle_bin`."""

from django.db import transaction
from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common import recycle_bin
from common.models import DeletedRecord
from common.object_registry import BUILT_IN
from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext, is_org_admin

_ENTRIES = {entry.key: entry for entry in BUILT_IN}


class _Pages(CappedLimitOffsetPagination):
    default_limit = 25
    max_limit = 100


class DeletedWithSerializer(serializers.Serializer):
    label = serializers.CharField()
    count = serializers.IntegerField()


class DeletedRecordSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()
    deleted_at = serializers.DateTimeField(source="created_at", read_only=True)
    expires_at = serializers.SerializerMethodField()
    deleted_by = serializers.SerializerMethodField(
        help_text="The member's name; null when they are gone"
    )
    also = serializers.SerializerMethodField(
        help_text="The records that were deleted with it"
    )

    class Meta:
        model = DeletedRecord
        fields = (
            "id",
            "object_key",
            "label",
            "record_id",
            "name",
            "deleted_at",
            "expires_at",
            "deleted_by",
            "also",
        )
        read_only_fields = fields

    def get_label(self, entry) -> str:
        return _ENTRIES[entry.object_key].label

    def get_expires_at(self, entry) -> OpenApiTypes.DATETIME:
        return serializers.DateTimeField().to_representation(
            recycle_bin.expires_at(entry)
        )

    def get_deleted_by(self, entry) -> str | None:
        person = entry.deleted_by
        return (person.user.name or person.user.email) if person else None

    def get_also(self, entry) -> DeletedWithSerializer(many=True):
        return [
            {
                "label": found.label.lower()
                if count == 1
                else found.label_plural.lower(),
                "count": count,
            }
            for key, count in entry.counts.items()
            if (found := _ENTRIES.get(key))
        ]


class _RecycleBinView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    def entry(self, request, pk):
        """Locked, so a second restore or delete waits and then finds nothing."""
        found = (
            recycle_bin.in_bin(request.profile)
            .select_for_update(of=("self",))
            .filter(pk=pk)
            .first()
        )
        if found is None:
            raise Http404("This is no longer in the recycle bin.")
        return found


class RecycleBinListView(_RecycleBinView):
    """Newest first. An admin sees everything, a member what they deleted."""

    @extend_schema(
        tags=["recycle-bin"],
        operation_id="recycle_bin_list",
        parameters=[
            OpenApiParameter("limit", OpenApiTypes.INT),
            OpenApiParameter("offset", OpenApiTypes.INT),
        ],
        responses={
            200: inline_serializer(
                name="RecycleBinListResponse",
                fields={
                    "count": serializers.IntegerField(),
                    "days": serializers.IntegerField(
                        help_text="How long a record stays in the bin"
                    ),
                    "results": DeletedRecordSerializer(many=True),
                },
            )
        },
    )
    def get(self, request):
        entries = (
            recycle_bin.in_bin(request.profile)
            .select_related("deleted_by__user")
            .defer("data")
            .order_by("-created_at", "pk")
        )
        pages = _Pages()
        page = pages.paginate_queryset(entries, request, view=self)
        return Response(
            {
                "count": pages.count,
                "days": recycle_bin.RETENTION_DAYS,
                "results": DeletedRecordSerializer(page, many=True).data,
            }
        )


class RecycleBinDetailView(_RecycleBinView):
    @extend_schema(
        tags=["recycle-bin"],
        operation_id="recycle_bin_destroy",
        description="Delete it for good, with its comments and files. Admins only.",
        responses={204: None},
    )
    @transaction.atomic
    def delete(self, request, pk):
        entry = self.entry(request, pk)
        if not is_org_admin(request.profile):
            return Response(
                {
                    "error": True,
                    "errors": "Only an organization admin can delete this for good.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        recycle_bin.purge(entry)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecycleBinRestoreView(_RecycleBinView):
    @extend_schema(
        tags=["recycle-bin"],
        operation_id="recycle_bin_restore",
        request=None,
        responses={
            200: inline_serializer(
                name="RecycleBinRestoreResponse",
                fields={
                    "object_key": serializers.CharField(),
                    "record_id": serializers.UUIDField(),
                    "links_lost": serializers.BooleanField(
                        help_text="Something it was linked to no longer exists"
                    ),
                },
            ),
            409: inline_serializer(
                name="RecycleBinRefusal",
                fields={
                    "error": serializers.BooleanField(),
                    "errors": serializers.CharField(),
                },
            ),
        },
    )
    @transaction.atomic
    def post(self, request, pk):
        entry = self.entry(request, pk)
        try:
            lost = recycle_bin.restore(entry, request.profile)
        except recycle_bin.CannotRestore as refusal:
            return Response(
                {"error": True, "errors": str(refusal)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            {
                "object_key": entry.object_key,
                "record_id": entry.record_id,
                "links_lost": lost,
            }
        )

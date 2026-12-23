"""``/api/{contacts,leads}/<id>/personal-data/``, for an admin answering a data
protection request: GET is all that is held about one person, POST erases it."""

from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.audit_log import audit_log
from common.object_registry import object_for_key
from common.permissions import HasOrgContext, may_configure
from common.personal_data import write_archive
from common.personal_erasure import KEPT, CannotErase, erase
from common.token_access import require_token_scopes


class PersonErasureSerializer(serializers.Serializer):
    confirm = serializers.CharField()

    def validate_confirm(self, value):
        if value != "ERASE":
            raise serializers.ValidationError(
                "Type ERASE to confirm. This cannot be undone."
            )
        return value


class PersonalDataView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)
    object_key = ""

    def _record(self, request, verb, *scopes):
        profile = request.profile
        if not may_configure(profile):
            raise PermissionDenied(f"Only an admin can {verb} a person's data.")
        # It reaches every module's records.
        require_token_scopes(*scopes)
        entry = object_for_key(profile.org, self.object_key)
        return get_object_or_404(
            entry.readable(profile).filter(org=profile.org).distinct(),
            pk=self.kwargs["pk"],
        )

    @extend_schema(
        responses={(200, "application/zip"): OpenApiTypes.BINARY},
    )
    def get(self, request, pk):
        record = self._record(request, "export", "*:read")
        archive = write_archive(record)
        audit_log.person_exported(
            request.user, record.org, self.object_key, record.pk, request
        )
        return FileResponse(
            archive,
            as_attachment=True,
            filename=f"personal-data-{timezone.localdate().isoformat()}.zip",
            content_type="application/zip",
        )

    @extend_schema(
        request=PersonErasureSerializer,
        responses=inline_serializer(
            "PersonErasureResponse",
            {
                "error": serializers.BooleanField(),
                "kept": inline_serializer(
                    "PersonErasureKept",
                    {name: serializers.IntegerField() for name in KEPT},
                ),
            },
        ),
    )
    def post(self, request, pk):
        record = self._record(request, "erase", "*:read", "*:write")
        PersonErasureSerializer(data=request.data).is_valid(raise_exception=True)
        org = record.org
        try:
            kept = erase(record)
        except CannotErase as reason:
            return Response({"error": True, "message": str(reason)}, status=400)
        audit_log.person_erased(request.user, org, self.object_key, pk, request)
        return Response({"error": False, "kept": kept})


class ContactPersonalDataView(PersonalDataView):
    object_key = "contact"


class LeadPersonalDataView(PersonalDataView):
    object_key = "lead"

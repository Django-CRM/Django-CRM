"""Custom reports (#782). What one may ask and how it is worked out is in
``common/reports.py``.

Routes (under /api/reports/):
    GET    /                 the caller's own reports and the org's shared ones
    POST   /                 save one
    GET    /options/         what each list can be grouped by and add up
    POST   /preview/         the figures for a report that is not saved
    GET    /<id>/            one report
    PATCH  /<id>/            change it, its owner only
    DELETE /<id>/            delete it, its owner or an admin
    GET    /<id>/data/       its figures, for whoever is asking
    GET    /<id>/export/     the same as CSV

A private report answers 404 to everyone but its owner, admins included. A
shared one is readable by the org, so a refused change to it is a 403.
"""

from django.db.models import Q
from django.db.models.functions import Lower
from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.csv_export import csv_response, export_filename
from common.lookups import get_scoped_or_404
from common.models import SavedReport
from common.permissions import HasOrgContext
from common.renderers import CSV_RENDERERS
from common.reports import (
    MAX_REPORTS,
    Definition,
    ReportDefinitionSerializer,
    SavedReportSerializer,
    csv_rows,
    may_delete_report,
    report_lists,
    run_report,
)
from common.token_access import require_token_scopes


class _FigureSerializer(serializers.Serializer):
    """Schema only. ``value`` is text: a whole number for a count, else an
    amount in ``currency``, null for an average of nothing."""

    currency = serializers.CharField(allow_null=True)
    count = serializers.IntegerField()
    value = serializers.CharField(allow_null=True)


class _ReportRowSerializer(_FigureSerializer):
    """Schema only: one group's figure. A group's ``value`` is null for the
    records that have none, and ``YYYY-MM`` for a month."""

    groups = inline_serializer(
        name="ReportGroupValue",
        fields={
            "value": serializers.CharField(allow_null=True),
            "label": serializers.CharField(),
        },
        many=True,
    )


class ReportDataSerializer(serializers.Serializer):
    """Schema only: what `common.reports.run_report` returns."""

    groups = inline_serializer(
        name="ReportGroup",
        fields={"key": serializers.CharField(), "label": serializers.CharField()},
        many=True,
    )
    measure = serializers.ChoiceField(choices=SavedReport.MEASURES)
    measure_label = serializers.CharField()
    rows = _ReportRowSerializer(many=True)
    totals = _FigureSerializer(many=True)
    overlapping = serializers.BooleanField(
        help_text="A record can count in more than one row, so rows may add up to more than the totals."
    )
    without_amount = serializers.IntegerField(
        help_text="Matching records left out of a sum or average because they have no amount."
    )
    truncated = serializers.BooleanField(
        help_text="There are more groups than were returned."
    )


_OPTIONS = inline_serializer(
    name="ReportOptions",
    fields={
        "lists": inline_serializer(
            name="ReportList",
            fields={
                "module": serializers.CharField(),
                "label": serializers.CharField(),
                "group_by": inline_serializer(
                    name="ReportGroupOption",
                    fields={
                        "key": serializers.CharField(),
                        "label": serializers.CharField(),
                        "overlapping": serializers.BooleanField(),
                    },
                    many=True,
                ),
                "amounts": inline_serializer(
                    name="ReportAmountOption",
                    fields={
                        "key": serializers.CharField(),
                        "label": serializers.CharField(),
                    },
                    many=True,
                ),
            },
            many=True,
        )
    },
)


def readable_reports(request):
    """The caller's own reports and the shared ones, on lists the org has.

    The organization API key acts as some admin it did not choose, so it gets
    the shared ones only, never that person's private reports.
    """
    profile = request.profile
    allowed = Q(is_shared=True)
    if not request.META.get("org_api_key_auth"):
        allowed |= Q(profile=profile)
    return SavedReport.objects.filter(
        allowed, org=profile.org, module__in=list(report_lists(profile.org))
    ).select_related("profile__user")


def get_report(request, pk):
    report = get_scoped_or_404(SavedReport, pk, request.profile.org)
    report = readable_reports(request).filter(pk=report.pk).first()
    if report is None:
        raise Http404(f"No such {SavedReport._meta.verbose_name}.")
    return report


def figures(request, definition, **kwargs):
    # The scope for `/api/reports/` says nothing about the records counted.
    require_token_scopes(f"{definition.module}:read")
    return run_report(request.profile, definition, **kwargs)


class ReportListView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        operation_id="reports_list",
        responses=inline_serializer(
            name="ReportListResponse",
            fields={
                "reports": SavedReportSerializer(many=True),
                "limit": serializers.IntegerField(),
            },
        ),
    )
    def get(self, request):
        reports = readable_reports(request).order_by(Lower("name"), "pk")
        return Response(
            {
                "reports": SavedReportSerializer(
                    reports, many=True, context={"request": request}
                ).data,
                "limit": MAX_REPORTS,
            }
        )

    @extend_schema(
        tags=["Reports"],
        request=SavedReportSerializer,
        responses={201: SavedReportSerializer},
    )
    def post(self, request):
        serializer = SavedReportSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(org=request.profile.org, profile=request.profile)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ReportOptionsView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(tags=["Reports"], responses=_OPTIONS)
    def get(self, request):
        org = request.profile.org
        return Response(
            {
                "lists": [
                    {
                        "module": name,
                        "label": source.title(org),
                        "group_by": [
                            {
                                "key": field.key,
                                "label": field.label,
                                "overlapping": field.overlapping,
                            }
                            for field in source.group_fields
                        ],
                        "amounts": [
                            {"key": key, "label": label}
                            for key, label in source.amounts.items()
                        ],
                    }
                    for name, source in report_lists(org).items()
                ]
            }
        )


class ReportPreviewView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        request=ReportDefinitionSerializer,
        responses=ReportDataSerializer,
    )
    def post(self, request):
        serializer = ReportDefinitionSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        unsaved = SavedReport(**serializer.validated_data)
        return Response(figures(request, Definition.of(unsaved)))


class ReportDetailView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(tags=["Reports"], responses=SavedReportSerializer)
    def get(self, request, pk):
        return Response(
            SavedReportSerializer(
                get_report(request, pk), context={"request": request}
            ).data
        )

    @extend_schema(
        tags=["Reports"],
        request=SavedReportSerializer,
        responses=SavedReportSerializer,
    )
    def patch(self, request, pk):
        report = get_report(request, pk)
        if report.profile_id != request.profile.id:
            raise PermissionDenied("Only the person who made a report can change it.")
        serializer = SavedReportSerializer(
            report, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(tags=["Reports"], responses={204: None})
    def delete(self, request, pk):
        report = get_report(request, pk)
        if not may_delete_report(request.profile, report):
            raise PermissionDenied(
                "Only the person who made a report or an admin can delete it."
            )
        report.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportDataView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(tags=["Reports"], responses=ReportDataSerializer)
    def get(self, request, pk):
        return Response(figures(request, Definition.of(get_report(request, pk))))


class ReportExportView(APIView):
    """Every group, not only the first `MAX_ROWS` the page shows."""

    permission_classes = (IsAuthenticated, HasOrgContext)
    renderer_classes = CSV_RENDERERS

    @extend_schema(tags=["Reports"], responses={(200, "text/csv"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        definition = Definition.of(get_report(request, pk))
        result = figures(request, definition, every_group=True)
        return csv_response(
            csv_rows(result),
            export_filename(f"report-{definition.module}"),
            request.profile.org,
        )

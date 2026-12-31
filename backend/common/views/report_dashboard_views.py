"""Dashboards made of saved reports (#782). Rules are in
``common/report_dashboards.py``; the figures come from each report's own
``/api/reports/<id>/data/``.

Routes (under /api/reports/dashboards/):
    GET    /         the caller's own dashboards and the org's shared ones
    POST   /         save one
    GET    /<id>/    one, with the reports on it that the caller may open
    PATCH  /<id>/    change it, its owner only
    DELETE /<id>/    delete it, its owner or an admin

As with a report, a private one answers 404 to everyone but its owner.
"""

from django.db.models.functions import Lower
from django.http import Http404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.lookups import get_scoped_or_404
from common.models import ReportDashboard
from common.permissions import HasOrgContext
from common.report_dashboards import (
    MAX_DASHBOARDS,
    MAX_REPORTS,
    ReportDashboardSerializer,
    ReportDashboardWriteSerializer,
    shown,
)
from common.reports import may_delete, readable


def get_dashboard(request, pk):
    found = get_scoped_or_404(ReportDashboard, pk, request.profile.org)
    found = readable(request, ReportDashboard).filter(pk=found.pk).first()
    if found is None:
        raise Http404("No such dashboard.")
    return found


class ReportDashboardListView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        operation_id="reports_dashboards_list",
        responses=inline_serializer(
            name="ReportDashboardListResponse",
            fields={
                "dashboards": ReportDashboardSerializer(many=True),
                "limit": serializers.IntegerField(),
                "report_limit": serializers.IntegerField(
                    help_text="How many reports one dashboard holds."
                ),
            },
        ),
    )
    def get(self, request):
        found = readable(request, ReportDashboard).order_by(Lower("name"), "pk")
        return Response(
            {
                "dashboards": shown(request, found),
                "limit": MAX_DASHBOARDS,
                "report_limit": MAX_REPORTS,
            }
        )

    @extend_schema(
        tags=["Reports"],
        request=ReportDashboardWriteSerializer,
        responses={201: ReportDashboardSerializer},
    )
    def post(self, request):
        serializer = ReportDashboardWriteSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        made = serializer.save(org=request.profile.org, profile=request.profile)
        return Response(shown(request, [made])[0], status=status.HTTP_201_CREATED)


class ReportDashboardDetailView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(tags=["Reports"], responses=ReportDashboardSerializer)
    def get(self, request, pk):
        return Response(shown(request, [get_dashboard(request, pk)])[0])

    @extend_schema(
        tags=["Reports"],
        request=ReportDashboardWriteSerializer,
        responses=ReportDashboardSerializer,
    )
    def patch(self, request, pk):
        dashboard = get_dashboard(request, pk)
        if dashboard.profile_id != request.profile.id:
            raise PermissionDenied(
                "Only the person who made a dashboard can change it."
            )
        serializer = ReportDashboardWriteSerializer(
            dashboard, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        return Response(shown(request, [serializer.save()])[0])

    @extend_schema(tags=["Reports"], responses={204: None})
    def delete(self, request, pk):
        dashboard = get_dashboard(request, pk)
        if not may_delete(request.profile, dashboard):
            raise PermissionDenied(
                "Only the person who made a dashboard or an admin can delete it."
            )
        dashboard.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

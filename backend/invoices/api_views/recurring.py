"""Repeating invoices."""

import json

from django.db import transaction
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.custom_fields import custom_field_filter
from common.custom_fields import validate_payload as validate_custom_fields_payload
from common.models import CustomFieldDefinition
from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext
from common.serializer import CustomFieldDefinitionSerializer
from invoices.api_views.schemas import (
    _MESSAGE,
    _RECURRING_DETAIL,
    _RECURRING_SAVED,
    RecurringInvoiceBodySerializer,
    _page,
    _saved,
)
from invoices.models import RecurringInvoice
from invoices.permissions import (
    delete_refusal,
    get_recurring_or_error,
    visible_recurring_qs,
)
from invoices.serializer import (
    RecurringInvoiceCreateSerializer,
    RecurringInvoiceListSerializer,
    RecurringInvoiceSerializer,
)


class RecurringInvoiceListView(APIView, CappedLimitOffsetPagination):
    """List and create recurring invoices"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Recurring Invoices"],
        operation_id="recurring_list",
        responses=_page(
            "RecurringInvoicePage", RecurringInvoiceListSerializer(many=True)
        ),
    )
    def get(self, request):
        # Non-admins see only schedules they created or are assigned to, the
        # same rule as the invoice and estimate lists.
        queryset = (
            visible_recurring_qs(request.profile)
            .select_related("account", "contact")
            .order_by("-created_at")
        )

        # Apply filters
        params = request.query_params
        if params.get("is_active"):
            is_active = params.get("is_active").lower() == "true"
            queryset = queryset.filter(is_active=is_active)

        queryset = queryset.filter(
            custom_field_filter("RecurringInvoice", request.profile.org, params)
        )

        results = self.paginate_queryset(queryset, request, view=self)
        return Response(
            {
                "count": self.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": RecurringInvoiceListSerializer(results, many=True).data,
            }
        )

    @extend_schema(
        tags=["Recurring Invoices"],
        operation_id="recurring_create",
        request=RecurringInvoiceBodySerializer,
        responses={201: _RECURRING_SAVED},
    )
    def post(self, request):
        cf_payload = request.data.get("custom_fields")
        if isinstance(cf_payload, str):
            try:
                cf_payload = json.loads(cf_payload)
            except (TypeError, ValueError):
                cf_payload = None
        cleaned_cf, cf_errors = validate_custom_fields_payload(
            "RecurringInvoice", cf_payload or {}, request.profile.org
        )
        if cf_errors:
            return Response(
                {"error": True, "errors": {"custom_fields": cf_errors}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = RecurringInvoiceCreateSerializer(
            data=request.data, request_obj=request, context={"request": request}
        )
        if serializer.is_valid():
            recurring = serializer.save(custom_fields=cleaned_cf)
            return Response(
                {
                    "error": False,
                    "message": "Recurring invoice created",
                    "recurring_invoice": RecurringInvoiceSerializer(recurring).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class RecurringInvoiceDetailView(APIView):
    """Retrieve, update, and delete a recurring invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Recurring Invoices"],
        operation_id="recurring_retrieve",
        responses=_RECURRING_DETAIL,
    )
    def get(self, request, pk):
        recurring, error = get_recurring_or_error(request, pk)
        if error:
            return error
        cf_definitions = CustomFieldDefinition.objects.filter(
            org=request.profile.org,
            target_model="RecurringInvoice",
            is_active=True,
        ).order_by("display_order", "label")
        return Response(
            {
                "recurring_invoice": RecurringInvoiceSerializer(recurring).data,
                "custom_field_definitions": CustomFieldDefinitionSerializer(
                    cf_definitions, many=True
                ).data,
            }
        )

    @extend_schema(
        tags=["Recurring Invoices"],
        operation_id="recurring_update",
        request=RecurringInvoiceBodySerializer(partial=True),
        responses=_RECURRING_SAVED,
    )
    @method_decorator(transaction.atomic)
    def put(self, request, pk):
        # Locked from the read to the full save, so a generation run that
        # moved next_generation_date meanwhile is not written back to the old
        # date, which would bill the same period twice.
        recurring, error = get_recurring_or_error(
            request, pk, queryset=RecurringInvoice.objects.select_for_update()
        )
        if error:
            return error

        save_kwargs = {}
        if "custom_fields" in request.data:
            cf_payload = request.data.get("custom_fields")
            if isinstance(cf_payload, str):
                try:
                    cf_payload = json.loads(cf_payload)
                except (TypeError, ValueError):
                    cf_payload = None
            cleaned_cf, cf_errors = validate_custom_fields_payload(
                "RecurringInvoice",
                cf_payload or {},
                request.profile.org,
                existing=recurring.custom_fields or {},
            )
            if cf_errors:
                return Response(
                    {"error": True, "errors": {"custom_fields": cf_errors}},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            save_kwargs["custom_fields"] = cleaned_cf

        serializer = RecurringInvoiceCreateSerializer(
            recurring,
            data=request.data,
            request_obj=request,
            context={"request": request},
            partial=True,
        )
        if serializer.is_valid():
            recurring = serializer.save(**save_kwargs)
            return Response(
                {
                    "error": False,
                    "message": "Recurring invoice updated",
                    "recurring_invoice": RecurringInvoiceSerializer(recurring).data,
                }
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @extend_schema(
        tags=["Recurring Invoices"],
        operation_id="recurring_destroy",
        responses={200: _MESSAGE},
    )
    def delete(self, request, pk):
        recurring, error = get_recurring_or_error(request, pk)
        error = error or delete_refusal(request, recurring)
        if error:
            return error

        recurring.delete()
        return Response(
            {"error": False, "message": "Recurring invoice deleted"},
            status=status.HTTP_200_OK,
        )


class RecurringInvoicePauseView(APIView):
    """Pause or resume a recurring invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Recurring Invoices"],
        operation_id="recurring_toggle",
        request=None,
        responses=_saved(
            "RecurringInvoiceToggled",
            "recurring_invoice",
            RecurringInvoiceListSerializer(),
        ),
    )
    @method_decorator(transaction.atomic)
    def post(self, request, pk):
        # Locked, so the flip reads the stored flag; narrow, so it writes
        # nothing a generation run changed.
        recurring, error = get_recurring_or_error(
            request, pk, queryset=RecurringInvoice.objects.select_for_update()
        )
        if error:
            return error

        recurring.is_active = not recurring.is_active
        recurring.save(update_fields=["is_active", "updated_at", "updated_by"])

        action = "resumed" if recurring.is_active else "paused"
        return Response(
            {
                "error": False,
                "message": f"Recurring invoice {action}",
                "recurring_invoice": RecurringInvoiceListSerializer(recurring).data,
            }
        )

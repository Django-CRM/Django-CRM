"""The lines of one invoice."""

from django.db import transaction
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import HasOrgContext
from invoices.api_views.schemas import _LINE_ITEM_SAVED, _MESSAGE
from invoices.models import Invoice, InvoiceLineItem
from invoices.permissions import get_invoice_or_error
from invoices.serializer import (
    InvoiceLineItemCreateSerializer,
    InvoiceLineItemSerializer,
    issued_lock_message,
)


def _issued_lock_response(invoice):
    """The 400 for a line change on an issued invoice, or None on a Draft.

    Checked after `get_invoice_or_error`, so a caller who cannot open the
    invoice learns nothing about its status.
    """
    message = issued_lock_message(invoice)
    if message is None:
        return None
    return Response(
        {"error": True, "message": message}, status=status.HTTP_400_BAD_REQUEST
    )


class InvoiceLineItemListView(APIView):
    """Manage line items for an invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoice Line Items"],
        operation_id="line_items_list",
        responses=InvoiceLineItemSerializer(many=True),
    )
    def get(self, request, invoice_id):
        invoice, error = get_invoice_or_error(request, invoice_id)
        if error:
            return error

        line_items = invoice.line_items.all().order_by("order")
        return Response(InvoiceLineItemSerializer(line_items, many=True).data)

    @extend_schema(
        tags=["Invoice Line Items"],
        operation_id="line_items_create",
        request=InvoiceLineItemCreateSerializer,
        responses={201: _LINE_ITEM_SAVED},
    )
    @method_decorator(transaction.atomic)
    def post(self, request, invoice_id):
        # Locked from the read to the save: the issued-document check sees the
        # status this save writes back, and a send cannot land in between.
        invoice, error = get_invoice_or_error(
            request, invoice_id, queryset=Invoice.objects.select_for_update()
        )
        if error:
            return error
        locked = _issued_lock_response(invoice)
        if locked:
            return locked

        serializer = InvoiceLineItemCreateSerializer(
            data=request.data, request_obj=request
        )
        if serializer.is_valid():
            line_item = serializer.save(invoice=invoice, org=request.profile.org)

            # Recalculate invoice totals
            invoice.recalculate_totals()
            invoice.save()

            return Response(
                {
                    "error": False,
                    "message": "Line item added",
                    "line_item": InvoiceLineItemSerializer(line_item).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class InvoiceLineItemDetailView(APIView):
    """Update or delete a single line item"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    def get_object(self, invoice_id, pk):
        return InvoiceLineItem.objects.filter(
            id=pk, invoice_id=invoice_id, org=self.request.profile.org
        ).first()

    @extend_schema(
        tags=["Invoice Line Items"],
        operation_id="line_items_update",
        request=InvoiceLineItemCreateSerializer(partial=True),
        responses=_LINE_ITEM_SAVED,
    )
    @method_decorator(transaction.atomic)
    def put(self, request, invoice_id, pk):
        # Locked from the read to the save: the issued-document check sees the
        # status this save writes back, and a send cannot land in between.
        invoice, error = get_invoice_or_error(
            request, invoice_id, queryset=Invoice.objects.select_for_update()
        )
        if error:
            return error
        locked = _issued_lock_response(invoice)
        if locked:
            return locked

        line_item = self.get_object(invoice_id, pk)
        if not line_item:
            return Response(
                {"error": True, "message": "Line item not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = InvoiceLineItemCreateSerializer(
            line_item, data=request.data, partial=True, request_obj=request
        )
        if serializer.is_valid():
            line_item = serializer.save()

            # Recalculate invoice totals
            line_item.invoice.recalculate_totals()
            line_item.invoice.save()

            return Response(
                {
                    "error": False,
                    "message": "Line item updated",
                    "line_item": InvoiceLineItemSerializer(line_item).data,
                }
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @extend_schema(
        tags=["Invoice Line Items"],
        operation_id="line_items_destroy",
        responses={200: _MESSAGE},
    )
    @method_decorator(transaction.atomic)
    def delete(self, request, invoice_id, pk):
        # Locked from the read to the save: the issued-document check sees the
        # status this save writes back, and a send cannot land in between.
        invoice, error = get_invoice_or_error(
            request, invoice_id, queryset=Invoice.objects.select_for_update()
        )
        if error:
            return error
        locked = _issued_lock_response(invoice)
        if locked:
            return locked

        line_item = self.get_object(invoice_id, pk)
        if not line_item:
            return Response(
                {"error": True, "message": "Line item not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        line_item.delete()

        # Recalculate invoice totals
        invoice.recalculate_totals()
        invoice.save()

        return Response(
            {"error": False, "message": "Line item deleted"},
            status=status.HTTP_200_OK,
        )

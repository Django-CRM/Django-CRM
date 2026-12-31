"""Payments recorded against an invoice."""

from django.db import transaction
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext
from invoices.api_views.schemas import _MESSAGE, _PAYMENT_SAVED
from invoices.models import Invoice, Payment
from invoices.permissions import get_invoice_or_error
from invoices.serializer import (
    InvoiceListSerializer,
    PaymentCreateSerializer,
    PaymentSerializer,
)


class PaymentListView(APIView, CappedLimitOffsetPagination):
    """List and create payments for an invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Payments"],
        operation_id="payments_list",
        responses=PaymentSerializer(many=True),
    )
    def get(self, request, invoice_id):
        invoice, error = get_invoice_or_error(request, invoice_id)
        if error:
            return error

        payments = invoice.payments.all().order_by("-payment_date")
        return Response(PaymentSerializer(payments, many=True).data)

    @extend_schema(
        tags=["Payments"],
        operation_id="payments_create",
        request=PaymentCreateSerializer,
        responses={201: _PAYMENT_SAVED},
    )
    @method_decorator(transaction.atomic)
    def post(self, request, invoice_id):
        # Locked, so the cancelled and amount-due checks in the serializer
        # judge the stored invoice: two payments at once cannot both pass
        # against the same balance, and a cancel cannot land in between.
        invoice, error = get_invoice_or_error(
            request, invoice_id, queryset=Invoice.objects.select_for_update()
        )
        if error:
            return error

        serializer = PaymentCreateSerializer(
            data=request.data, context={"invoice": invoice}
        )
        if serializer.is_valid():
            payment = serializer.save(invoice=invoice, org=request.profile.org)
            # update_invoice_payment wrote a fresh copy, not this one.
            invoice.refresh_from_db()
            return Response(
                {
                    "error": False,
                    "message": "Payment recorded",
                    "payment": PaymentSerializer(payment).data,
                    "invoice": InvoiceListSerializer(invoice).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class PaymentDetailView(APIView):
    """Delete a payment"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Payments"],
        operation_id="payments_destroy",
        responses={200: _MESSAGE},
    )
    def delete(self, request, invoice_id, pk):
        _, error = get_invoice_or_error(request, invoice_id)
        if error:
            return error

        payment = (
            Payment.objects.filter(
                id=pk, invoice_id=invoice_id, org=request.profile.org
            )
            .select_related("invoice")
            .first()
        )
        if not payment:
            return Response(
                {"error": True, "message": "Payment not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        payment.delete()
        return Response(
            {"error": False, "message": "Payment deleted"},
            status=status.HTTP_200_OK,
        )

"""Invoices: the list, one invoice, and what is done to it."""

import datetime
import json
import logging

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.custom_fields import custom_field_filter
from common.custom_fields import validate_payload as validate_custom_fields_payload
from common.email_blocks import undeliverable
from common.models import Attachments, Comment, CustomFieldDefinition
from common.money import currency_block, group_by_currency
from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext
from common.serializer import (
    AttachmentsSerializer,
    CommentSerializer,
    CustomFieldDefinitionSerializer,
)
from common.throttles import LimitsSentEmail
from common.validators import date_param, uuid_param
from invoices.api_views.schemas import (
    _INVOICE_DETAIL,
    _INVOICE_SAVED,
    _INVOICE_TOTALS,
    _MESSAGE,
    InvoiceBodySerializer,
    _page,
)
from invoices.models import UNPAID_STATUSES, Invoice, InvoiceLineItem, payments_of
from invoices.pdf import PdfRefused, generate_invoice_filename, generate_invoice_pdf
from invoices.permissions import get_invoice_or_error, visible_invoices_qs
from invoices.serializer import (
    InvoiceCreateSerializer,
    InvoiceHistorySerializer,
    InvoiceListSerializer,
    InvoiceSerializer,
    PaymentCreateSerializer,
)
from invoices.tasks import create_invoice_history, send_email, send_invoice_to_client

logger = logging.getLogger(__name__)


def filter_invoices(queryset, params, org):
    """Narrow ``queryset`` by the invoice list's query string, and order it.

    The list and the CSV export both call this over `visible_invoices_qs`, so a
    downloaded file holds exactly the invoices the page would show with the
    same filters. It used to be the list view's own `filter_queryset`, beside
    an inline copy of the read rule. ``org``'s custom fields type the
    ``cf_<key>`` filters.
    """
    # Search by invoice number or title (limit length to prevent expensive queries)
    search = params.get("search")
    if search:
        search = search[:100]  # Limit search term length
        queryset = queryset.filter(
            Q(invoice_title__icontains=search)
            | Q(invoice_number__icontains=search)
            | Q(client_name__icontains=search)
            | Q(client_email__icontains=search)
        ).distinct()

    # Filter by status
    if params.get("status"):
        queryset = queryset.filter(status=params.get("status"))

    # Filter by the related record, when one was named
    for related in ("account", "contact", "opportunity"):
        related_id = uuid_param(params, related)
        if related_id:
            queryset = queryset.filter(**{f"{related}_id": related_id})

    # Filter by assigned user
    assigned_to = uuid_param(params, "assigned_to")
    if assigned_to:
        queryset = queryset.filter(assigned_to__id=assigned_to)

    # Filter by created_by
    created_by = uuid_param(params, "created_by")
    if created_by:
        queryset = queryset.filter(created_by__id=created_by)

    # Filter by date range. Parsed first: raw text reached the date lookup
    # and a malformed day answered 500.
    for field, lookup in (
        ("issue_date_gte", "issue_date__gte"),
        ("issue_date_lte", "issue_date__lte"),
        ("due_date_gte", "due_date__gte"),
        ("due_date_lte", "due_date__lte"),
    ):
        day = date_param(params, field)
        if day:
            queryset = queryset.filter(**{lookup: day})

    queryset = queryset.filter(custom_field_filter("Invoice", org, params))

    # Sorting
    sort = params.get("sort", "-created_at")
    if sort.lstrip("-") in [
        "created_at",
        "due_date",
        "issue_date",
        "total_amount",
        "status",
    ]:
        queryset = queryset.order_by(sort)

    return queryset


class InvoiceListView(APIView, CappedLimitOffsetPagination):
    """List and create invoices"""

    permission_classes = (IsAuthenticated, HasOrgContext)
    model = Invoice

    def get_queryset(self):
        """Every invoice the caller may open, before the query string."""
        return (
            visible_invoices_qs(self.request.profile)
            .select_related("account", "contact", "opportunity", "created_by")
            .prefetch_related("line_items", "payments", "assigned_to")
        )

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_list",
        responses=_page(
            "InvoicePage", InvoiceListSerializer(many=True), {"totals": _INVOICE_TOTALS}
        ),
    )
    def get(self, request, *args, **kwargs):
        base = self.get_queryset()
        queryset = filter_invoices(base, request.query_params, request.profile.org)
        results = self.paginate_queryset(queryset, request, view=self)
        serializer = InvoiceListSerializer(results, many=True)

        return Response(
            {
                "count": self.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": serializer.data,
                # Header figures over everything the caller can see, not just
                # this page or the current filter -- v1 summed the loaded page,
                # so the pills disagreed with the rows.
                "totals": self._totals(base),
            }
        )

    def _totals(self, queryset):
        """Aggregate the list-header figures in a single query, per currency.

        Computed over a subquery of the visible pks rather than ``queryset``
        directly: the non-admin queryset joins ``assigned_to`` (an M2M), and a
        ``Sum`` across that join multiplies an invoice's amount by its number
        of assignees. ``pk__in`` drops the join so the sums are honest.

        Money is shaped by ``currency_block``, as in the reports: amounts in
        different currencies are never added together.
        """
        scoped = Invoice.objects.filter(pk__in=queryset.values("pk"))
        today = timezone.localdate()
        unpaid = Q(status__in=UNPAID_STATUSES)
        quarter_start = datetime.date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)

        needs_action = Q(status="Draft") | (unpaid & Q(due_date__lt=today))
        groups = group_by_currency(
            scoped,
            count=Count("id"),
            outstanding=Sum("amount_due", filter=unpaid),
            overdue=Sum("amount_due", filter=unpaid & Q(due_date__lt=today)),
            due_this_month=Sum(
                "total_amount",
                filter=unpaid
                & Q(due_date__year=today.year, due_date__month=today.month),
            ),
            draft=Sum("total_amount", filter=Q(status="Draft")),
            # A *count* (not an amount) for the sidebar badge: invoices waiting
            # on this person -- drafts to send, plus anything overdue to chase.
            action_needed=Count("id", filter=needs_action),
        )
        group_by_currency(
            payments_of(scoped).filter(payment_date__gte=quarter_start),
            groups,
            paid_this_quarter=Sum("amount"),
        )
        return currency_block(
            groups,
            money=(
                "outstanding",
                "overdue",
                "due_this_month",
                "paid_this_quarter",
                "draft",
            ),
            counts=("count", "action_needed"),
        )

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_create",
        request=InvoiceBodySerializer,
        responses={201: _INVOICE_SAVED},
    )
    def post(self, request, *args, **kwargs):
        cf_payload = request.data.get("custom_fields")
        if isinstance(cf_payload, str):
            try:
                cf_payload = json.loads(cf_payload)
            except (TypeError, ValueError):
                cf_payload = None
        cleaned_cf, cf_errors = validate_custom_fields_payload(
            "Invoice", cf_payload or {}, request.profile.org
        )
        if cf_errors:
            return Response(
                {"error": True, "errors": {"custom_fields": cf_errors}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = InvoiceCreateSerializer(
            data=request.data, request_obj=request, context={"request": request}
        )

        if serializer.is_valid():
            invoice = serializer.save(custom_fields=cleaned_cf)

            # Create history entry
            create_invoice_history.delay(
                str(invoice.id),
                str(request.profile.id),
                [],
                str(request.profile.org.id),
            )

            # Send notification email to assigned users
            assigned_to_ids = list(invoice.assigned_to.values_list("id", flat=True))
            if assigned_to_ids:
                send_email.delay(
                    str(invoice.id),
                    [str(uid) for uid in assigned_to_ids],
                    str(request.profile.org.id),
                    domain=getattr(settings, "DOMAIN_NAME", "localhost"),
                    protocol=request.scheme,
                )

            return Response(
                {
                    "error": False,
                    "message": "Invoice created successfully",
                    "invoice": InvoiceSerializer(invoice).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class InvoiceDetailView(APIView):
    """Retrieve and update a single invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)
    model = Invoice

    def get_object(self, pk):
        return self.model.objects.filter(id=pk, org=self.request.profile.org).first()

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_retrieve",
        responses=_INVOICE_DETAIL,
    )
    def get(self, request, pk, format=None):
        invoice, error = get_invoice_or_error(request, pk)
        if error:
            return error

        # Get attachments and comments
        invoice_content_type = ContentType.objects.get_for_model(Invoice)
        attachments = Attachments.objects.filter(
            content_type=invoice_content_type,
            object_id=invoice.id,
            org=request.profile.org,
        ).order_by("-created_at", "-id")
        comments = Comment.objects.filter(
            content_type=invoice_content_type,
            object_id=invoice.id,
            org=request.profile.org,
        ).order_by("-created_at", "-id")

        cf_definitions = CustomFieldDefinition.objects.filter(
            org=request.profile.org,
            target_model="Invoice",
            is_active=True,
        ).order_by("display_order", "label")

        return Response(
            {
                "invoice": InvoiceSerializer(invoice).data,
                "attachments": AttachmentsSerializer(attachments, many=True).data,
                "comments": CommentSerializer(comments, many=True).data,
                "history": InvoiceHistorySerializer(
                    invoice.invoice_history.all(), many=True
                ).data,
                "custom_field_definitions": CustomFieldDefinitionSerializer(
                    cf_definitions, many=True
                ).data,
            }
        )

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_update",
        request=InvoiceBodySerializer(partial=True),
        responses=_INVOICE_SAVED,
    )
    def put(self, request, pk, format=None):
        with transaction.atomic():
            response, invoice = self._update(request, pk)
        if invoice is not None:
            # After the commit, so the history task reads the saved row.
            create_invoice_history.delay(
                str(invoice.id),
                str(request.profile.id),
                [],
                str(request.profile.org.id),
            )
        return response

    def _update(self, request, pk):
        """``(response, saved_invoice_or_None)``, run inside the transaction."""
        # Locked from the read to the save: the issued-document check sees the
        # status this save writes back, and a send cannot land in between.
        invoice, error = get_invoice_or_error(
            request, pk, queryset=Invoice.objects.select_for_update()
        )
        if error:
            return error, None

        save_kwargs = {}
        if "custom_fields" in request.data:
            cf_payload = request.data.get("custom_fields")
            if isinstance(cf_payload, str):
                try:
                    cf_payload = json.loads(cf_payload)
                except (TypeError, ValueError):
                    cf_payload = None
            cleaned_cf, cf_errors = validate_custom_fields_payload(
                "Invoice",
                cf_payload or {},
                request.profile.org,
                existing=invoice.custom_fields or {},
            )
            if cf_errors:
                return Response(
                    {"error": True, "errors": {"custom_fields": cf_errors}},
                    status=status.HTTP_400_BAD_REQUEST,
                ), None
            save_kwargs["custom_fields"] = cleaned_cf

        serializer = InvoiceCreateSerializer(
            invoice,
            data=request.data,
            request_obj=request,
            context={"request": request},
            partial=True,
        )

        if not serializer.is_valid():
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            ), None

        invoice = serializer.save(**save_kwargs)
        return Response(
            {
                "error": False,
                "message": "Invoice updated successfully",
                "invoice": InvoiceSerializer(invoice).data,
            }
        ), invoice


NO_RECIPIENT = "There is no email address to send this to. Add one to its contact."


class InvoiceSendView(LimitsSentEmail, APIView):
    """Send invoice to client via email"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_send",
        request=None,
        responses=_MESSAGE,
    )
    def post(self, request, pk):
        with transaction.atomic():
            # Locked, so this full save cannot write back a copy read before
            # an edit or payment committed.
            invoice, error = get_invoice_or_error(
                request, pk, queryset=Invoice.objects.select_for_update()
            )
            if error:
                return error

            # A settled invoice must not be re-sent: doing so would overwrite
            # sent_at/is_email_sent and mail the client about a closed invoice.
            if invoice.status in ("Paid", "Cancelled"):
                return Response(
                    {
                        "error": True,
                        "message": f"Cannot send a {invoice.status.lower()} invoice",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not invoice.recipient_email:
                return Response(
                    {"error": True, "message": NO_RECIPIENT},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            dead = undeliverable(invoice.recipient_email)
            if dead:
                return Response(
                    {"error": True, "message": dead}, status=status.HTTP_400_BAD_REQUEST
                )

            # Update status and sent_at
            if invoice.status == "Draft":
                invoice.status = "Sent"
            invoice.sent_at = timezone.now()
            invoice.is_email_sent = True
            invoice.save()

        # Send invoice email to client
        send_invoice_to_client.delay(
            str(invoice.id),
            str(request.profile.org.id),
            domain=getattr(settings, "DOMAIN_NAME", "localhost"),
            protocol=request.scheme,
        )

        return Response({"error": False, "message": "Invoice sent successfully"})


class InvoiceMarkPaidView(APIView):
    """Mark invoice as paid"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_mark_paid",
        # Every field is optional: no amount settles the whole balance.
        request=PaymentCreateSerializer(partial=True),
        responses=_INVOICE_SAVED,
    )
    @method_decorator(transaction.atomic)
    def post(self, request, pk):
        # Locked, as in PaymentListView.post: the default amount and the
        # serializer's cancelled and amount-due checks read the stored
        # invoice, so two clicks at once record one payment, not two.
        invoice, error = get_invoice_or_error(
            request, pk, queryset=Invoice.objects.select_for_update()
        )
        if error:
            return error

        # Fall back to settling the outstanding balance, but route everything
        # through the serializer so the amount is validated either way.
        payload = {
            "amount": request.data.get("amount", invoice.amount_due),
            "payment_method": request.data.get("payment_method", "OTHER"),
            "payment_date": request.data.get("payment_date", timezone.localdate()),
            "reference_number": request.data.get("reference_number", ""),
            "notes": request.data.get("notes", ""),
        }
        serializer = PaymentCreateSerializer(data=payload, context={"invoice": invoice})
        if not serializer.is_valid():
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save(invoice=invoice, org=request.profile.org)

        # Refresh invoice from DB to get updated payment totals
        invoice.refresh_from_db()

        return Response(
            {
                "error": False,
                "message": "Payment recorded successfully",
                "invoice": InvoiceSerializer(invoice).data,
            }
        )


class InvoiceDuplicateView(APIView):
    """Duplicate an existing invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_duplicate",
        request=None,
        responses={201: _INVOICE_SAVED},
    )
    def post(self, request, pk):
        original, error = get_invoice_or_error(request, pk)
        if error:
            return error

        with transaction.atomic():
            # Create duplicate invoice
            new_invoice = Invoice.objects.create(
                invoice_title=f"Copy of {original.invoice_title}"[:100],
                status="Draft",
                account=original.account,
                contact=original.contact,
                opportunity=original.opportunity,
                client_name=original.client_name,
                client_email=original.client_email,
                client_phone=original.client_phone,
                billing_address_line=original.billing_address_line,
                billing_city=original.billing_city,
                billing_state=original.billing_state,
                billing_postcode=original.billing_postcode,
                billing_country=original.billing_country,
                client_address_line=original.client_address_line,
                client_city=original.client_city,
                client_state=original.client_state,
                client_postcode=original.client_postcode,
                client_country=original.client_country,
                discount_type=original.discount_type,
                discount_value=original.discount_value,
                tax_rate=original.tax_rate,
                shipping_amount=original.shipping_amount,
                currency=original.currency,
                issue_date=timezone.localdate(),
                payment_terms=original.payment_terms,
                reminder_enabled=original.reminder_enabled,
                reminder_days_before=original.reminder_days_before,
                reminder_days_after=original.reminder_days_after,
                reminder_frequency=original.reminder_frequency,
                template=original.template,
                notes=original.notes,
                terms=original.terms,
                org=request.profile.org,
            )
            new_invoice.assigned_to.set(original.assigned_to.all())
            new_invoice.teams.set(original.teams.all())

            # Copy line items
            for item in original.line_items.all():
                InvoiceLineItem.objects.create(
                    invoice=new_invoice,
                    product=item.product,
                    name=item.name,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    discount_type=item.discount_type,
                    discount_value=item.discount_value,
                    tax_rate=item.tax_rate,
                    order=item.order,
                    org=request.profile.org,
                )

            # Recalculate totals
            new_invoice.recalculate_totals()
            new_invoice.save()

            return Response(
                {
                    "error": False,
                    "message": "Invoice duplicated successfully",
                    "invoice": InvoiceSerializer(new_invoice).data,
                },
                status=status.HTTP_201_CREATED,
            )


class InvoiceCancelView(APIView):
    """Cancel an invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_cancel",
        request=None,
        responses=_INVOICE_SAVED,
    )
    @method_decorator(transaction.atomic)
    def post(self, request, pk):
        # Locked, so the Paid check below sees a payment that commits first
        # and a payment arriving after waits and then sees Cancelled.
        invoice, error = get_invoice_or_error(
            request, pk, queryset=Invoice.objects.select_for_update()
        )
        if error:
            return error

        # Cannot cancel already cancelled invoices
        if invoice.status == "Cancelled":
            return Response(
                {"error": True, "message": "Invoice is already cancelled"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Cannot cancel paid invoices
        if invoice.status == "Paid":
            return Response(
                {"error": True, "message": "Cannot cancel a paid invoice"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Cancel the invoice
        invoice.status = "Cancelled"
        invoice.cancelled_at = timezone.now()
        invoice.save(
            update_fields=["status", "cancelled_at", "updated_at", "updated_by"]
        )

        return Response(
            {
                "error": False,
                "message": "Invoice cancelled successfully",
                "invoice": InvoiceSerializer(invoice).data,
            }
        )


class InvoicePDFView(APIView):
    """Generate and download invoice PDF"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoices"],
        operation_id="invoices_pdf",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request, pk):
        invoice, error = get_invoice_or_error(request, pk)
        if error:
            return error

        return _pdf_response(
            lambda: generate_invoice_pdf(invoice), generate_invoice_filename(invoice)
        )


def _pdf_response(render, filename):
    """The PDF ``render()`` makes, as a download named ``filename``.

    503 when a custom template is refused (`PdfRefused`) or WeasyPrint is not
    installed, 500 when the render fails; both are
    logged. Shared by the invoice, estimate and account statement PDF views.
    """
    try:
        pdf_content = render()
    except PdfRefused as refused:
        return Response(
            {"error": True, "message": str(refused)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except ImportError:
        logger.exception("PDF generation library not available")
        return Response(
            {"error": True, "message": "PDF generation unavailable"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except Exception:
        logger.exception("Failed to generate %s", filename)
        return Response(
            {"error": True, "message": "Failed to generate PDF"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response

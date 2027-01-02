"""Estimates, and turning one into an invoice."""

import json

from django.db import transaction
from django.db.models import Q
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
from common.models import CustomFieldDefinition
from common.modules import module_is_available
from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext
from common.serializer import CustomFieldDefinitionSerializer
from common.throttles import LimitsSentEmail
from common.validators import uuid_param
from invoices.api_views.invoices import NO_RECIPIENT, _pdf_response
from invoices.api_views.schemas import (
    _ESTIMATE_CONVERTED,
    _ESTIMATE_DETAIL,
    _ESTIMATE_SAVED,
    _MESSAGE,
    EstimateBodySerializer,
    _page,
)
from invoices.approvals import refusal as approval_refusal
from invoices.approvals import standing as approval_standing
from invoices.models import Estimate, Invoice, InvoiceLineItem
from invoices.pdf import generate_estimate_filename, generate_estimate_pdf
from invoices.permissions import (
    delete_refusal,
    get_estimate_or_error,
    visible_estimates_qs,
    visible_invoices_qs,
)
from invoices.proposals import start_requested_project
from invoices.serializer import (
    DepositInvoiceSerializer,
    EstimateCreateSerializer,
    EstimateListSerializer,
    EstimateSerializer,
    InvoiceSerializer,
)
from projects.access import visible_projects_qs


def _estimate_link_visibility(profile, estimates):
    """The ids of the projects and deposit invoices on ``estimates`` that
    ``profile`` may open, one query each for the page: seeing an estimate is
    not access to what its acceptance made."""

    def visible(qs, ids):
        if not ids:
            return set()
        return set(qs.filter(id__in=ids).order_by().values_list("id", flat=True))

    projects = {e.project_id for e in estimates if e.project_id}
    if not module_is_available(profile.org, "projects"):
        projects = set()
    deposits = {e.deposit_invoice_id for e in estimates if e.deposit_invoice_id}
    return {
        "visible_project_ids": visible(visible_projects_qs(profile), projects),
        "visible_invoice_ids": visible(visible_invoices_qs(profile), deposits),
    }


class EstimateListView(APIView, CappedLimitOffsetPagination):
    """List and create estimates"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    def get_queryset(self):
        """Every estimate the caller may open, before the query string."""
        return (
            visible_estimates_qs(self.request.profile)
            .select_related(
                "account",
                "contact",
                "opportunity",
                "created_by",
                "converted_to_invoice",
                "project",
                "deposit_invoice",
            )
            .defer("signature_strokes")
        )

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_list",
        responses=_page("EstimatePage", EstimateListSerializer(many=True)),
    )
    def get(self, request):
        queryset = self.get_queryset()

        # Apply filters
        params = request.query_params
        if params.get("status"):
            queryset = queryset.filter(status=params.get("status"))
        # Parsed first, as the invoice list does: raw text reached the UUID
        # lookup and a malformed id answered 500.
        account_id = uuid_param(params, "account")
        if account_id:
            queryset = queryset.filter(account_id=account_id)
        if params.get("search"):
            search = params.get("search")
            queryset = queryset.filter(
                Q(estimate_number__icontains=search)
                | Q(title__icontains=search)
                | Q(client_name__icontains=search)
            )

        queryset = queryset.filter(
            custom_field_filter("Estimate", request.profile.org, params)
        )

        results = self.paginate_queryset(
            queryset.order_by("-created_at"), request, view=self
        )
        context = _estimate_link_visibility(request.profile, results)
        context["approvals"] = approval_standing(results, request.profile.org)
        return Response(
            {
                "count": self.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": EstimateListSerializer(
                    results, many=True, context=context
                ).data,
            }
        )

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_create",
        request=EstimateBodySerializer,
        responses={201: _ESTIMATE_SAVED},
    )
    def post(self, request):
        cf_payload = request.data.get("custom_fields")
        if isinstance(cf_payload, str):
            try:
                cf_payload = json.loads(cf_payload)
            except (TypeError, ValueError):
                cf_payload = None
        cleaned_cf, cf_errors = validate_custom_fields_payload(
            "Estimate", cf_payload or {}, request.profile.org
        )
        if cf_errors:
            return Response(
                {"error": True, "errors": {"custom_fields": cf_errors}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = EstimateCreateSerializer(
            data=request.data, request_obj=request, context={"request": request}
        )
        if serializer.is_valid():
            estimate = serializer.save(custom_fields=cleaned_cf)
            return Response(
                {
                    "error": False,
                    "message": "Estimate created",
                    "estimate": EstimateSerializer(estimate).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class EstimateDetailView(APIView):
    """Retrieve, update, and delete an estimate"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_retrieve",
        responses=_ESTIMATE_DETAIL,
    )
    def get(self, request, pk):
        estimate, error = get_estimate_or_error(request, pk)
        if error:
            return error
        cf_definitions = CustomFieldDefinition.objects.filter(
            org=request.profile.org,
            target_model="Estimate",
            is_active=True,
        ).order_by("display_order", "label")
        return Response(
            {
                "estimate": EstimateSerializer(estimate).data,
                "custom_field_definitions": CustomFieldDefinitionSerializer(
                    cf_definitions, many=True
                ).data,
            }
        )

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_update",
        request=EstimateBodySerializer(partial=True),
        responses=_ESTIMATE_SAVED,
    )
    @method_decorator(transaction.atomic)
    def put(self, request, pk):
        # Locked from the read to the save: the issued-document check sees the
        # status this save writes back, and a send cannot land in between.
        estimate, error = get_estimate_or_error(
            request, pk, queryset=Estimate.objects.select_for_update()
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
                "Estimate",
                cf_payload or {},
                request.profile.org,
                existing=estimate.custom_fields or {},
            )
            if cf_errors:
                return Response(
                    {"error": True, "errors": {"custom_fields": cf_errors}},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            save_kwargs["custom_fields"] = cleaned_cf

        serializer = EstimateCreateSerializer(
            estimate,
            data=request.data,
            request_obj=request,
            context={"request": request},
            partial=True,
        )
        if serializer.is_valid():
            estimate = serializer.save(**save_kwargs)
            return Response(
                {
                    "error": False,
                    "message": "Estimate updated",
                    "estimate": EstimateSerializer(estimate).data,
                }
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_destroy",
        responses={200: _MESSAGE},
    )
    def delete(self, request, pk):
        estimate, error = get_estimate_or_error(request, pk)
        error = error or delete_refusal(request, estimate)
        if error:
            return error

        estimate.delete()
        return Response(
            {"error": False, "message": "Estimate deleted"},
            status=status.HTTP_200_OK,
        )


class EstimateConvertView(APIView):
    """Convert an estimate to an invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_convert",
        request=None,
        responses={201: _ESTIMATE_CONVERTED},
    )
    @method_decorator(transaction.atomic)
    def post(self, request, pk):
        # Locked, so two converts at once cannot both pass the check below and
        # raise two invoices, and the save cannot write back a stale copy.
        estimate, error = get_estimate_or_error(
            request, pk, queryset=Estimate.objects.select_for_update()
        )
        if error:
            return error

        if estimate.converted_to_invoice:
            return Response(
                {"error": True, "message": "Estimate already converted to invoice"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        unapproved = approval_refusal(estimate, "invoiced")
        if unapproved:
            return Response(
                {"error": True, "message": unapproved},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            # Raising the invoice first must not skip the project the client's
            # acceptance would have started. No deposit: the whole estimate is
            # being invoiced.
            project = start_requested_project(estimate)
            invoice = Invoice.objects.create(
                invoice_title=estimate.title,
                status="Draft",
                account=estimate.account,
                contact=estimate.contact,
                opportunity=estimate.opportunity,
                project=project,
                client_name=estimate.client_name,
                client_email=estimate.client_email,
                client_phone=estimate.client_phone,
                client_address_line=estimate.client_address_line,
                client_city=estimate.client_city,
                client_state=estimate.client_state,
                client_postcode=estimate.client_postcode,
                client_country=estimate.client_country,
                subtotal=estimate.subtotal,
                discount_type=estimate.discount_type,
                discount_value=estimate.discount_value,
                tax_rate=estimate.tax_rate,
                currency=estimate.currency,
                issue_date=timezone.localdate(),
                notes=estimate.notes,
                terms=estimate.terms,
                org=request.profile.org,
            )
            invoice.assigned_to.set(estimate.assigned_to.all())
            invoice.teams.set(estimate.teams.all())

            # Copy line items
            for item in estimate.line_items.all():
                InvoiceLineItem.objects.create(
                    invoice=invoice,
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
            invoice.recalculate_totals()
            invoice.save()

            # Update estimate
            # A client's refusal, and a date that passed, stay on record.
            if estimate.status not in ("Declined", "Expired"):
                estimate.status = "Accepted"
                # The client's own acceptance keeps its date.
                estimate.accepted_at = estimate.accepted_at or timezone.now()
            estimate.converted_to_invoice = invoice
            estimate.save()

        # The full invoice bills every line: invoice lines cannot be negative,
        # so taking the deposit off is the person's edit before sending.
        deposit = estimate.deposit_invoice
        if deposit is not None and deposit.status == "Cancelled":
            deposit = None
        return Response(
            {
                "error": False,
                "message": "Estimate converted to invoice",
                "invoice": InvoiceSerializer(invoice).data,
                "deposit_invoice": (
                    DepositInvoiceSerializer(deposit).data if deposit else None
                ),
            },
            status=status.HTTP_201_CREATED,
        )


class EstimateSendView(LimitsSentEmail, APIView):
    """Send estimate to client via email"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_send",
        request=None,
        responses=_MESSAGE,
    )
    def post(self, request, pk):
        with transaction.atomic():
            refused = self._mark_sent(request, pk)
        if refused is not None:
            return refused

        # Trigger async email task, after the commit so it reads the saved row
        from invoices.tasks import send_estimate_to_client

        send_estimate_to_client.delay(str(pk), str(request.profile.org.id))

        return Response({"error": False, "message": "Estimate sent successfully"})

    def _mark_sent(self, request, pk):
        """Mark it sent and return None, or return the refusal. Runs inside the
        transaction, on a locked row, so this full save cannot write back a
        copy read before an edit committed."""
        estimate, error = get_estimate_or_error(
            request, pk, queryset=Estimate.objects.select_for_update()
        )
        if error:
            return error

        # A settled quote must not be re-sent, the same rule InvoiceSendView
        # applies for the same reason: sending overwrites sent_at and mails the
        # client about a quote that is closed. Accepted belongs here too, since
        # an agreed quote should be converted rather than re-quoted.
        if estimate.status in ("Accepted", "Declined", "Expired"):
            return Response(
                {
                    "error": True,
                    "message": f"Cannot send a {estimate.status.lower()} estimate",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Checked separately from the status above, not folded into it.
        # `check_expired_estimates` flips Sent/Viewed to Expired on a daily
        # schedule, so between the expiry date passing and that task running an
        # estimate reads as "Sent" while `is_expired` is already true. Testing
        # only the status would send a quote at a price that has lapsed on any
        # day the task has not run yet. `PublicEstimateAcceptView` asks the
        # same question in the same order for the same reason.
        if estimate.is_expired:
            return Response(
                {
                    "error": True,
                    "message": (
                        f"This estimate expired on {estimate.expiry_date}. "
                        "Update the expiry date or raise a new quote before "
                        "sending it."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        dead = estimate.recipient_email and undeliverable(estimate.recipient_email)
        if dead:
            return Response(
                {"error": True, "message": dead}, status=status.HTTP_400_BAD_REQUEST
            )

        unapproved = approval_refusal(estimate, "sent")
        if unapproved:
            return Response(
                {"error": True, "message": unapproved},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not estimate.recipient_email:
            return Response(
                {"error": True, "message": NO_RECIPIENT},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update status and sent_at
        if estimate.status == "Draft":
            estimate.status = "Sent"
        estimate.sent_at = timezone.now()
        estimate.save()
        return None


class EstimatePDFView(APIView):
    """Generate and download estimate PDF"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_pdf",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request, pk):
        # The old inline check compared request.profile (a Profile) to
        # estimate.created_by (a User), which is always unequal -- so the
        # estimate's creator was denied their own PDF while assignees got it.
        # get_estimate_or_error compares created_by against request.user.
        estimate, error = get_estimate_or_error(request, pk)
        if error:
            return error

        return _pdf_response(
            lambda: generate_estimate_pdf(estimate, signing_record=True),
            generate_estimate_filename(estimate),
        )

"""Invoices made from a deal, or from tracked time."""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Account
from cases.services.billing import GROUPINGS
from common.modules import module_is_available, module_off_response
from common.permissions import HasOrgContext, is_org_admin
from common.validators import payload_id_list, validate_date, validate_uuid
from contacts.access import visible_contacts_qs
from invoices.api_views.schemas import _INVOICE_SAVED
from invoices.models import Invoice, InvoiceLineItem
from invoices.serializer import InvoiceSerializer, validate_document_account
from invoices.tasks import create_invoice_history


def _first_visible_contact(contacts, profile):
    """The contact a generated invoice is billed to, or None.

    ``contacts`` is a deal's or an account's contacts manager. A record can
    keep contacts linked that the caller may not open (an edit keeps what it
    cannot see), and a bare ``.first()`` could pick one of those and hand the
    caller its name on an invoice they then own. So only contacts the caller
    may open are candidates, which also keeps it inside their org. Newest
    first, the contact list's own order, with the id breaking ties so the
    answer does not change between calls.
    """
    return (
        contacts.filter(id__in=visible_contacts_qs(profile).values("id"))
        .order_by("-created_at", "id")
        .first()
    )


class InvoiceFromOpportunityView(APIView):
    """
    Create an invoice from a won opportunity.
    Copies all line items from the opportunity to the new invoice.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        operation_id="invoice_from_opportunity",
        request=None,
        tags=["Invoices"],
        description="Create an invoice from a won opportunity with line items",
        responses={
            201: _INVOICE_SAVED,
            400: {"description": "Bad request - opportunity not won or no line items"},
            404: {"description": "Opportunity not found"},
        },
    )
    def post(self, request, opportunity_id, *args, **kwargs):
        """Create invoice from opportunity"""
        from opportunity.access import visible_deals_qs
        from opportunity.workflow import WON

        org = request.profile.org

        # A deal the caller may not open answers exactly like one that does
        # not exist, so this endpoint cannot be used to probe for deal ids.
        opportunity = (
            visible_deals_qs(request.profile)
            .filter(id=opportunity_id)
            .prefetch_related("line_items", "contacts")
            .first()
        )

        if not opportunity:
            return Response(
                {"error": True, "message": "Opportunity not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Verify the opportunity sits in a won stage, whatever it is called.
        stage = opportunity.current_stage()
        if stage is None or stage.kind != WON:
            return Response(
                {
                    "error": True,
                    "message": "Invoice can only be created from won opportunities",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Verify opportunity has line items
        line_items = opportunity.line_items.all()
        if not line_items.exists():
            return Response(
                {
                    "error": True,
                    "message": "Opportunity has no products/line items to invoice",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if opportunity has an account
        if not opportunity.account:
            return Response(
                {
                    "error": True,
                    "message": "Opportunity must have an account to create an invoice",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # The account the invoice is billed to, under the rule the create
        # serializers apply: seeing the deal is not access to its account, and
        # the invoice this makes would hand the caller the account's name.
        try:
            validate_document_account(opportunity.account_id, request.profile, None)
        except ValidationError as exc:
            return Response(
                {"error": True, "message": str(exc.detail[0])},
                status=status.HTTP_400_BAD_REQUEST,
            )

        primary_contact = _first_visible_contact(opportunity.contacts, request.profile)

        if not primary_contact:
            return Response(
                {
                    "error": True,
                    "message": "Opportunity must have at least one contact you can "
                    "open to create an invoice",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            # Invoice.save() allocates the number from the org's own sequence
            # (generate_invoice_number).
            invoice = Invoice.objects.create(
                invoice_title=f"Invoice for {opportunity.name}"[
                    : Invoice._meta.get_field("invoice_title").max_length
                ],
                account=opportunity.account,
                contact=primary_contact,
                opportunity=opportunity,
                currency=opportunity.currency or org.default_currency,
                status="Draft",
                issue_date=timezone.localdate(),
                due_date=timezone.localdate() + timedelta(days=30),
                org=org,
            )

            # Copy opportunity assigned users to invoice
            if opportunity.assigned_to.exists():
                invoice.assigned_to.set(opportunity.assigned_to.all())

            # Copy line items from opportunity to invoice
            for opp_item in line_items:
                InvoiceLineItem.objects.create(
                    invoice=invoice,
                    product=opp_item.product,
                    name=opp_item.name,
                    description=opp_item.description,
                    quantity=opp_item.quantity,
                    unit_price=opp_item.unit_price,
                    discount_type=opp_item.discount_type or "",
                    discount_value=opp_item.discount_value,
                    tax_rate=Decimal("0"),  # No tax at creation, user can add later
                    order=opp_item.order,
                    org=org,
                )

            invoice.recalculate_totals()
            invoice.save()

        create_invoice_history.delay(
            str(invoice.id), str(request.profile.id), [], str(org.id)
        )

        # Return the created invoice
        return Response(
            {
                "error": False,
                "message": "Invoice created successfully from opportunity",
                "invoice": InvoiceSerializer(invoice).data,
            },
            status=status.HTTP_201_CREATED,
        )


class InvoiceFromTimeEntriesView(APIView):
    """``POST /api/invoices/from-time-entries/``, turn billable time entries
    into a draft invoice (Tier 3 time-tracking).

    Body: ``{"account_id": "<uuid>", "entry_ids": ["<uuid>", ...]}`` to bill
    ticket time, or ``{"project_id": "<uuid>"}`` to bill a project, with
    optional ``entry_ids`` and ``up_to`` (a date, today by default); without
    ``entry_ids`` that is every stopped, billable, unbilled entry on the
    project started on or before ``up_to``. ``group_by`` is ``entry`` (the
    default), ``person``, ``task`` or ``single``.

    Org admins and Django superusers only; anyone else gets a 403 before the
    body is read. Billing time is a finance action over the whole org's
    logged hours, while a member may only see their own entries
    (``cases.time_views._visible_entry_qs``), so a member could otherwise
    bill a colleague's time and then read it back as the invoice's creator.

    Every entry must be on a ticket whose account is ``account_id``, or on
    the project. An entry elsewhere is a 400 and nothing is written. The
    account, project and entries are looked up inside the caller's org, so
    another org's ids answer 404.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        request=inline_serializer(
            "InvoiceFromTimeEntriesRequest",
            {
                "account_id": serializers.UUIDField(required=False),
                "project_id": serializers.UUIDField(required=False),
                "entry_ids": serializers.ListField(
                    child=serializers.UUIDField(), required=False
                ),
                "group_by": serializers.ChoiceField(choices=GROUPINGS, required=False),
                "up_to": serializers.DateField(required=False),
            },
        ),
        responses={
            201: inline_serializer(
                "InvoiceFromTimeEntries",
                {
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                    "invoice_id": serializers.UUIDField(),
                    "invoice_number": serializers.CharField(),
                    "currency": serializers.CharField(),
                    "line_count": serializers.IntegerField(),
                    "entry_ids": serializers.ListField(child=serializers.UUIDField()),
                    "project_id": serializers.UUIDField(allow_null=True),
                },
            )
        },
    )
    def post(self, request, *args, **kwargs):
        from cases.models import TimeEntry
        from cases.services.billing import (
            TimeEntryInvoicingError,
            attach_entries_to_invoice,
            build_invoice_lines_from_entries,
        )
        from projects.burn import unbilled_entries
        from projects.models import Project

        if not is_org_admin(request.profile):
            return Response(
                {
                    "error": True,
                    "message": "Only admins can create invoices from time entries.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        org = request.profile.org
        account_id = request.data.get("account_id")
        project_id = request.data.get("project_id")
        if bool(account_id) == bool(project_id):
            return Response(
                {"error": True, "message": "Send either account_id or project_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        group_by = request.data.get("group_by") or "entry"
        if group_by not in GROUPINGS:
            return Response(
                {
                    "error": True,
                    "message": f"group_by must be one of {', '.join(GROUPINGS)}.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        validate_uuid(
            account_id or project_id, "account_id" if account_id else "project_id"
        )
        # Deduplicated as UUIDs, not strings, so the same id sent twice (or
        # once upper-case, once lower) is one entry rather than a false 404.
        entry_ids = {
            uuid.UUID(str(i))
            for i in payload_id_list(request.data.get("entry_ids"), "entry_ids")
        }

        project = None
        if project_id:
            if not module_is_available(org, "projects"):
                return module_off_response(org, "projects")
            up_to = (
                validate_date(request.data["up_to"], "up_to")
                if request.data.get("up_to")
                else timezone.localdate()
            )
            project = Project.objects.filter(id=project_id, org=org).first()
            if project is None:
                return Response(
                    {"error": True, "message": "Project not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            account = project.account
        else:
            if not module_is_available(org, "tickets"):
                return module_off_response(org, "tickets")
            if not entry_ids:
                return Response(
                    {"error": True, "message": "entry_ids must be a non-empty list."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            account = Account.objects.filter(id=account_id, org=org).first()
            if account is None:
                return Response(
                    {"error": True, "message": "Account not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        with transaction.atomic():
            # `of=("self",)`: `case` and `project` are nullable joins, and
            # Postgres refuses FOR UPDATE on the nullable side of one.
            if project is not None and not entry_ids:
                locked = unbilled_entries(project, up_to)
            else:
                locked = TimeEntry.objects.filter(id__in=entry_ids, org=org)
            entries = list(
                locked.select_for_update(of=("self",)).select_related(
                    "case", "project", "task", "profile__user"
                )
            )
            if entry_ids and len(entries) != len(entry_ids):
                return Response(
                    {
                        "error": True,
                        "message": "One or more time entries were not found.",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
            if not entries:
                return Response(
                    {
                        "error": True,
                        "message": "This project has no unbilled time to bill.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            for entry in entries:
                if project is not None and entry.project_id != project.id:
                    message = f"Time entry {entry.id} is not on this project."
                elif project is None and (
                    entry.case_id is None or entry.case.account_id != account.id
                ):
                    message = (
                        f"Time entry {entry.id} is not on a ticket for this account."
                    )
                else:
                    continue
                return Response(
                    {"error": True, "message": message},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                currency, lines = build_invoice_lines_from_entries(
                    entries,
                    group_by,
                    single_label=project.name if project else "Time",
                )
            except TimeEntryInvoicingError as exc:
                return Response(
                    {"error": True, "message": str(exc)},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            primary_contact = _first_visible_contact(account.contacts, request.profile)

            title = (
                f"{project.name}, time to {up_to:%Y-%m-%d}"
                if project
                else f"Time entries, {timezone.localdate():%Y-%m-%d}"
            )
            # Invoice.save() generates invoice_number, public_token, due_date,
            # and recalculates totals. We just hand it the high-level fields.
            invoice = Invoice.objects.create(
                invoice_title=title[:100],
                account=account,
                contact=primary_contact,
                currency=currency,
                status="Draft",
                project=project,
                org=org,
            )
            for line in lines:
                InvoiceLineItem.objects.create(invoice=invoice, org=org, **line)

            attach_entries_to_invoice(entries, invoice)
            invoice.recalculate_totals()
            invoice.save()

        return Response(
            {
                "error": False,
                "message": "Draft invoice created from time entries.",
                "invoice_id": str(invoice.id),
                "invoice_number": invoice.invoice_number,
                "currency": currency,
                "line_count": len(lines),
                "entry_ids": [str(e.id) for e in entries],
                "project_id": str(project.id) if project else None,
            },
            status=status.HTTP_201_CREATED,
        )

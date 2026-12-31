"""A statement of one account."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Account
from common.permissions import HasOrgContext
from invoices.api_views.invoices import _pdf_response
from invoices.api_views.reports import _forbid_non_admin_reports
from invoices.pdf import generate_statement_filename, generate_statement_pdf
from invoices.serializer import AccountStatementSerializer
from invoices.statements import build_statement, statement_period


def _statement_or_error(request, account_id):
    """``(account, statement, None)``, or ``(None, None, response)`` to return.

    Admin-only before anything else, so a member learns nothing about which
    accounts exist. Then the account, in the caller's org or a 404. A bad
    period raises the ValidationError DRF answers with a 400.
    """
    denied = _forbid_non_admin_reports(request, "account statements")
    if denied:
        return None, None, denied
    account = Account.objects.filter(id=account_id, org=request.profile.org).first()
    if account is None:
        return (
            None,
            None,
            Response(
                {"error": True, "message": "Account not found"},
                status=status.HTTP_404_NOT_FOUND,
            ),
        )
    start, end = statement_period(request.GET)
    return account, build_statement(account, start, end), None


class AccountStatementView(APIView):
    """An account's statement for a period: per currency, the opening balance,
    the period's invoices, payments and cancellations with a running balance,
    and the closing balance. See `invoices.statements`."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        operation_id="account_statement",
        responses=AccountStatementSerializer,
    )
    def get(self, request, account_id):
        _, statement, error = _statement_or_error(request, account_id)
        if error:
            return error
        return Response(AccountStatementSerializer(statement).data)


class AccountStatementPDFView(APIView):
    """The same statement as a PDF."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        operation_id="account_statement_pdf",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request, account_id):
        account, statement, error = _statement_or_error(request, account_id)
        if error:
            return error
        return _pdf_response(
            lambda: generate_statement_pdf(account, statement),
            generate_statement_filename(statement),
        )

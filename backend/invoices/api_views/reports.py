"""The invoice dashboard and the money reports."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.money import currency_block, group_by_currency
from common.permissions import HasOrgContext, is_org_admin
from common.validators import date_param
from invoices.api_views.schemas import _AGING_REPORT, _DASHBOARD, _REVENUE_REPORT
from invoices.models import (
    NOT_ISSUED,
    UNPAID_STATUSES,
    Estimate,
    Invoice,
    payments_of,
)


def _forbid_non_admin_reports(request, subject="invoice reports"):
    """Return a 403 Response for non-admins, or None to allow.

    The invoice reports are org-wide financial roll-ups -- total invoiced and
    collected, revenue by month, AR aging, who owes what across every account.
    That is management data. The invoice and estimate *lists* scope a non-admin
    to their own and assigned records; a report that ignored that scoping and
    showed the whole org's revenue and receivables to any member would be the
    leak those scopes exist to prevent. So the three report endpoints are
    admin-only (Django superusers included), the same bar as the org and team
    settings.

    Account statements are held to the same bar: one sums every invoice on an
    account, including ones a member may not open, and one built from only the
    invoices a member can see would show the customer a wrong balance.
    """
    if not is_org_admin(request.profile):
        return Response(
            {
                "error": True,
                "message": f"Only an administrator can view {subject}.",
            },
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def _tally_by_currency(invoices):
    """``{currency: {"count", "amount"}}`` of amount due over a list."""
    groups = {}
    for inv in invoices:
        entry = groups.setdefault(inv.currency, {"count": 0, "amount": Decimal("0")})
        entry["count"] += 1
        entry["amount"] += inv.amount_due or Decimal("0")
    return groups


class InvoiceDashboardView(APIView):
    """Dashboard summary for invoices"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        operation_id="dashboard",
        responses=_DASHBOARD,
    )
    def get(self, request):
        denied = _forbid_non_admin_reports(request)
        if denied:
            return denied

        org = request.profile.org
        today = timezone.localdate()
        thirty_days_ago = today - timedelta(days=30)

        # Total invoices
        all_invoices = Invoice.objects.filter(org=org)
        issued = all_invoices.exclude(status__in=NOT_ISSUED)

        # Status counts
        status_counts = (
            all_invoices.values("status").annotate(count=Count("id")).order_by("status")
        )

        # Financial summary, per currency (see currency_block).
        summary = group_by_currency(all_invoices, total_paid=Sum("amount_paid"))
        group_by_currency(
            issued,
            summary,
            total_invoiced=Sum("total_amount"),
            total_due=Sum("amount_due"),
        )
        summary = currency_block(
            summary,
            money=("total_invoiced", "total_paid", "total_due"),
        )

        # Overdue invoices
        overdue_invoices = all_invoices.filter(
            status__in=UNPAID_STATUSES,
            due_date__lt=today,
        )
        overdue = currency_block(
            group_by_currency(
                overdue_invoices, count=Count("id"), amount=Sum("amount_due")
            ),
            money=("amount",),
            counts=("count",),
        )

        # Recent activity (last 30 days)
        recent_invoices = all_invoices.filter(created_at__date__gte=thirty_days_ago)
        recent_paid = all_invoices.filter(paid_at__date__gte=thirty_days_ago)

        recent = group_by_currency(
            payments_of(all_invoices).filter(payment_date__gte=thirty_days_ago),
            revenue_30d=Sum("amount"),
        )
        group_by_currency(
            recent_invoices.exclude(status__in=NOT_ISSUED),
            recent,
            invoiced_30d=Sum("total_amount"),
        )
        recent = currency_block(recent, money=("revenue_30d", "invoiced_30d"))

        # Average days from issue to payment, over paid invoices that carry both
        # dates. Computed in Python so it does not depend on a database-specific
        # date-difference expression; the paid set is bounded.
        paid_with_dates = all_invoices.filter(
            paid_at__isnull=False, issue_date__isnull=False
        ).only("paid_at", "issue_date")
        pay_gaps = [
            (timezone.localdate(inv.paid_at) - inv.issue_date).days
            for inv in paid_with_dates
        ]
        average_days_to_pay = round(sum(pay_gaps) / len(pay_gaps)) if pay_gaps else 0

        # Estimates summary
        all_estimates = Estimate.objects.filter(org=org)
        estimates_pending = all_estimates.filter(status__in=["Sent", "Viewed"]).count()
        estimates_accepted = all_estimates.filter(status="Accepted").count()
        estimates_declined = all_estimates.filter(status="Declined").count()

        return Response(
            {
                "summary": summary,
                "invoice_count": all_invoices.count(),
                "average_days_to_pay": average_days_to_pay,
                "status_counts": {
                    item["status"]: item["count"] for item in status_counts
                },
                "overdue": overdue,
                "recent_activity": {
                    **recent,
                    "invoices_created_30d": recent_invoices.count(),
                    "invoices_paid_30d": recent_paid.count(),
                },
                "estimates": {
                    "pending": estimates_pending,
                    "accepted": estimates_accepted,
                    "declined": estimates_declined,
                },
            }
        )


class RevenueReportView(APIView):
    """Revenue report with date range and grouping"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        operation_id="revenue_report",
        responses=_REVENUE_REPORT,
    )
    def get(self, request):
        denied = _forbid_non_admin_reports(request)
        if denied:
            return denied

        org = request.profile.org

        # Date range filters
        params = request.query_params
        start_date = date_param(params, "start_date") or (
            timezone.localdate() - timedelta(days=365)
        )
        end_date = date_param(params, "end_date") or timezone.localdate()
        if end_date < start_date:
            raise ValidationError(
                {"end_date": ["The end date must be on or after the start date."]}
            )
        group_by = request.GET.get("group_by", "month")  # day, week, month, year

        from django.db.models.functions import (
            TruncDay,
            TruncMonth,
            TruncWeek,
            TruncYear,
        )

        trunc = {
            "day": TruncDay,
            "week": TruncWeek,
            "year": TruncYear,
        }.get(group_by, TruncMonth)

        # Two series over the same window, on two different dates: money
        # *collected* is grouped by payment date, money *invoiced* by issue_date. They
        # do not line up period to period -- an invoice raised in one month is
        # paid in another -- which is the whole point the chart is trying to
        # show, so both are returned and merged by period rather than divided.
        # Every payment counts when it was made, part payments included.
        payments = payments_of(Invoice.objects.filter(org=org)).filter(
            payment_date__gte=start_date, payment_date__lte=end_date
        )
        figures = {
            "revenue": Sum("amount"),
            "count": Count("invoice", distinct=True),
        }
        paid_grouped = (
            payments.annotate(period=trunc("payment_date"))
            .values("period", "currency")
            .annotate(**figures)
            .order_by()
        )

        invoiced_invoices = Invoice.objects.filter(
            org=org,
            issue_date__gte=start_date,
            issue_date__lte=end_date,
        ).exclude(status__in=NOT_ISSUED)
        invoiced_grouped = (
            invoiced_invoices.annotate(period=trunc("issue_date"))
            .values("period", "currency")
            .annotate(invoiced=Sum("total_amount"))
            .order_by()
        )

        # Merge the two series into period -> currency -> figures.
        periods = {}
        for item in [*paid_grouped, *invoiced_grouped]:
            period = item.pop("period")
            key = period.strftime("%Y-%m-%d") if period else None
            periods.setdefault(key, {}).setdefault(item.pop("currency"), {}).update(
                item
            )

        series = {"money": ("invoiced", "revenue"), "counts": ("count",)}
        data = [
            {"period": key, **currency_block(periods[key], **series)}
            for key in sorted(periods, key=lambda k: (k is None, k))
        ]

        total = group_by_currency(payments, **figures)
        group_by_currency(invoiced_invoices, total, invoiced=Sum("total_amount"))

        return Response(
            {
                "start_date": str(start_date),
                "end_date": str(end_date),
                "group_by": group_by,
                "data": data,
                "total": currency_block(total, **series),
            }
        )


class AgingReportView(APIView):
    """Accounts receivable aging report"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Reports"],
        operation_id="aging_report",
        responses=_AGING_REPORT,
    )
    def get(self, request):
        denied = _forbid_non_admin_reports(request)
        if denied:
            return denied

        org = request.profile.org
        today = timezone.localdate()

        # Get unpaid invoices. select_related the account so the by-account
        # roll-up below does not fire a query per invoice.
        unpaid_invoices = Invoice.objects.filter(
            org=org,
            status__in=UNPAID_STATUSES,
            amount_due__gt=0,
        ).select_related("account")

        # Categorize by age
        current = []  # Not yet due
        days_1_30 = []
        days_31_60 = []
        days_61_90 = []
        over_90 = []
        # Overdue money rolled up by who owes it -- the "who owes it" table needs
        # a per-account view the capped per-bucket invoice lists cannot give.
        by_account = {}

        for invoice in unpaid_invoices:
            if not invoice.due_date:
                current.append(invoice)
                continue

            days_overdue = (today - invoice.due_date).days

            if days_overdue <= 0:
                current.append(invoice)
                continue

            if days_overdue <= 30:
                days_1_30.append(invoice)
            elif days_overdue <= 60:
                days_31_60.append(invoice)
            elif days_overdue <= 90:
                days_61_90.append(invoice)
            else:
                over_90.append(invoice)

            # Only genuinely-overdue invoices (past their due date) roll up here,
            # one row per account and currency so unlike money is never added.
            account_id = str(invoice.account_id) if invoice.account_id else None
            key = (account_id, invoice.currency)
            entry = by_account.get(key)
            if entry is None:
                entry = {
                    "id": account_id,
                    "currency": invoice.currency,
                    "name": (
                        invoice.account.name
                        if invoice.account_id
                        else (invoice.client_name or "No account")
                    ),
                    "count": 0,
                    "oldest_days": 0,
                    "amount": Decimal("0"),
                }
                by_account[key] = entry
            entry["count"] += 1
            entry["amount"] += invoice.amount_due or Decimal("0")
            entry["oldest_days"] = max(entry["oldest_days"], days_overdue)

        def tally(invoices):
            return currency_block(
                _tally_by_currency(invoices), money=("amount",), counts=("count",)
            )

        def summarize(invoices):
            return {
                **tally(invoices),
                "invoices": [
                    {
                        "id": str(inv.id),
                        "invoice_number": inv.invoice_number,
                        "client_name": inv.client_name,
                        "due_date": str(inv.due_date) if inv.due_date else None,
                        "amount_due": str(inv.amount_due),
                        "currency": inv.currency,
                        "days_overdue": (
                            (today - inv.due_date).days if inv.due_date else 0
                        ),
                    }
                    for inv in invoices[:10]  # Limit to 10 per category
                ],
            }

        overdue_invoices = days_1_30 + days_31_60 + days_61_90 + over_90

        # Largest first within each currency; amounts are only comparable there.
        by_account_rows = [
            {**row, "amount": str(row["amount"])}
            for row in sorted(
                by_account.values(), key=lambda r: (r["currency"], -r["amount"])
            )
        ]

        return Response(
            {
                "current": summarize(current),
                "1_30_days": summarize(days_1_30),
                "31_60_days": summarize(days_31_60),
                "61_90_days": summarize(days_61_90),
                "over_90_days": summarize(over_90),
                "overdue": tally(overdue_invoices),
                "by_account": by_account_rows,
                "total": tally(current + overdue_invoices),
            }
        )

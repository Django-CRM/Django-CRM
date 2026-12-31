"""Response and request schemas the invoice views share."""

from drf_spectacular.utils import inline_serializer
from rest_framework import serializers

from common.serializer import (
    AttachmentsSerializer,
    CommentSerializer,
    CustomFieldDefinitionSerializer,
)
from invoices.serializer import (
    DepositInvoiceSerializer,
    EstimateCreateSerializer,
    EstimateSerializer,
    InvoiceCreateSerializer,
    InvoiceHistorySerializer,
    InvoiceLineItemSerializer,
    InvoiceListSerializer,
    InvoiceSerializer,
    PaymentSerializer,
    ProductSerializer,
    RecurringInvoiceCreateSerializer,
    RecurringInvoiceSerializer,
)

# RESPONSE SCHEMAS


def _money(**kwargs):
    # No max_digits: a figure summed over many documents can outgrow one.
    return serializers.DecimalField(max_digits=None, decimal_places=2, **kwargs)


def _currency_block(name, money=(), counts=(), extra=None, many=False):
    """The schema of a ``common.money.currency_block`` with these fields."""
    row = inline_serializer(
        f"{name}Currency",
        {
            "currency": serializers.CharField(),
            **{f: serializers.IntegerField() for f in counts},
            **{f: _money() for f in money},
        },
        many=True,
    )
    return inline_serializer(
        name,
        {
            **{f: _money(allow_null=True) for f in money},
            **{f: serializers.IntegerField() for f in counts},
            **(extra or {}),
            "by_currency": row,
        },
        many=many,
    )


def _page(name, results, extra=None):
    """A ``CappedLimitOffsetPagination`` envelope around ``results``."""
    return inline_serializer(
        name,
        {
            "count": serializers.IntegerField(),
            "next": serializers.URLField(allow_null=True),
            "previous": serializers.URLField(allow_null=True),
            "results": results,
            **(extra or {}),
        },
    )


def _saved(name, key, record):
    """``{error, message, <key>: record}``, the answer to most writes here."""
    return inline_serializer(
        name,
        {
            "error": serializers.BooleanField(),
            "message": serializers.CharField(),
            key: record,
        },
    )


_MESSAGE = inline_serializer(
    "InvoicesMessage",
    {"error": serializers.BooleanField(), "message": serializers.CharField()},
)
_INVOICE_SAVED = _saved("InvoiceSaved", "invoice", InvoiceSerializer())
_INVOICE_TOTALS = _currency_block(
    "InvoiceTotals",
    money=("outstanding", "overdue", "due_this_month", "paid_this_quarter", "draft"),
    counts=("count", "action_needed"),
)
_INVOICE_DETAIL = inline_serializer(
    "InvoiceDetail",
    {
        "invoice": InvoiceSerializer(),
        "attachments": AttachmentsSerializer(many=True),
        "comments": CommentSerializer(many=True),
        "history": InvoiceHistorySerializer(many=True),
        "custom_field_definitions": CustomFieldDefinitionSerializer(many=True),
    },
)
_LINE_ITEM_SAVED = _saved(
    "InvoiceLineItemSaved", "line_item", InvoiceLineItemSerializer()
)
_PAYMENT_SAVED = inline_serializer(
    "PaymentSaved",
    {
        "error": serializers.BooleanField(),
        "message": serializers.CharField(),
        "payment": PaymentSerializer(),
        "invoice": InvoiceListSerializer(),
    },
)
_PRODUCT_SAVED = _saved("ProductSaved", "product", ProductSerializer())
_ESTIMATE_SAVED = _saved("EstimateSaved", "estimate", EstimateSerializer())
_ESTIMATE_CONVERTED = inline_serializer(
    "EstimateConverted",
    {
        "error": serializers.BooleanField(),
        "message": serializers.CharField(),
        "invoice": InvoiceSerializer(),
        "deposit_invoice": DepositInvoiceSerializer(allow_null=True),
    },
)
_ESTIMATE_DETAIL = inline_serializer(
    "EstimateDetail",
    {
        "estimate": EstimateSerializer(),
        "custom_field_definitions": CustomFieldDefinitionSerializer(many=True),
    },
)
_RECURRING_SAVED = _saved(
    "RecurringInvoiceSaved", "recurring_invoice", RecurringInvoiceSerializer()
)
_RECURRING_DETAIL = inline_serializer(
    "RecurringInvoiceDetail",
    {
        "recurring_invoice": RecurringInvoiceSerializer(),
        "custom_field_definitions": CustomFieldDefinitionSerializer(many=True),
    },
)
_COMMENT_SAVED = _saved("InvoiceCommentSaved", "comment", CommentSerializer())
_DASHBOARD = inline_serializer(
    "InvoiceDashboard",
    {
        "summary": _currency_block(
            "InvoiceDashboardSummary",
            money=("total_invoiced", "total_paid", "total_due"),
        ),
        "invoice_count": serializers.IntegerField(),
        "average_days_to_pay": serializers.IntegerField(),
        "status_counts": serializers.DictField(child=serializers.IntegerField()),
        "overdue": _currency_block(
            "InvoiceDashboardOverdue", money=("amount",), counts=("count",)
        ),
        "recent_activity": _currency_block(
            "InvoiceDashboardRecent",
            money=("revenue_30d", "invoiced_30d"),
            extra={
                "invoices_created_30d": serializers.IntegerField(),
                "invoices_paid_30d": serializers.IntegerField(),
            },
        ),
        "estimates": inline_serializer(
            "InvoiceDashboardEstimates",
            {
                "pending": serializers.IntegerField(),
                "accepted": serializers.IntegerField(),
                "declined": serializers.IntegerField(),
            },
        ),
    },
)
_REVENUE_SERIES = {"money": ("invoiced", "revenue"), "counts": ("count",)}
_REVENUE_REPORT = inline_serializer(
    "RevenueReport",
    {
        "start_date": serializers.DateField(),
        "end_date": serializers.DateField(),
        "group_by": serializers.CharField(),
        "data": _currency_block(
            "RevenuePeriod",
            **_REVENUE_SERIES,
            extra={"period": serializers.DateField(allow_null=True)},
            many=True,
        ),
        "total": _currency_block("RevenueTotals", **_REVENUE_SERIES),
    },
)
_AGING_TALLY = {"money": ("amount",), "counts": ("count",)}


# Factories, not shared instances: one field instance under several keys of a
# serializer is bound once, so the schema would keep only the last key.
def _aging_total():
    return _currency_block("AgingTally", **_AGING_TALLY)


def _aging_bucket():
    return _currency_block(
        "AgingBucket",
        **_AGING_TALLY,
        extra={
            "invoices": inline_serializer(
                "AgingInvoice",
                {
                    "id": serializers.UUIDField(),
                    "invoice_number": serializers.CharField(allow_null=True),
                    "client_name": serializers.CharField(allow_null=True),
                    "due_date": serializers.DateField(allow_null=True),
                    "amount_due": _money(),
                    "currency": serializers.CharField(),
                    "days_overdue": serializers.IntegerField(),
                },
                many=True,
            )
        },
    )


_AGING_REPORT = inline_serializer(
    "AgingReport",
    {
        "current": _aging_bucket(),
        "1_30_days": _aging_bucket(),
        "31_60_days": _aging_bucket(),
        "61_90_days": _aging_bucket(),
        "over_90_days": _aging_bucket(),
        "overdue": _aging_total(),
        "by_account": inline_serializer(
            "AgingAccount",
            {
                "id": serializers.UUIDField(allow_null=True),
                "currency": serializers.CharField(),
                "name": serializers.CharField(),
                "count": serializers.IntegerField(),
                "oldest_days": serializers.IntegerField(),
                "amount": _money(),
            },
            many=True,
        ),
        "total": _aging_total(),
    },
)


# REQUEST SCHEMAS
# The write bodies carry `custom_fields` beside the serializer's own fields;
# the views validate it against the org's definitions, not the serializer.


class InvoiceBodySerializer(InvoiceCreateSerializer):
    custom_fields = serializers.DictField(required=False)

    class Meta(InvoiceCreateSerializer.Meta):
        fields = (*InvoiceCreateSerializer.Meta.fields, "custom_fields")


class EstimateBodySerializer(EstimateCreateSerializer):
    custom_fields = serializers.DictField(required=False)

    class Meta(EstimateCreateSerializer.Meta):
        fields = (*EstimateCreateSerializer.Meta.fields, "custom_fields")


class RecurringInvoiceBodySerializer(RecurringInvoiceCreateSerializer):
    custom_fields = serializers.DictField(required=False)

    class Meta(RecurringInvoiceCreateSerializer.Meta):
        fields = (*RecurringInvoiceCreateSerializer.Meta.fields, "custom_fields")

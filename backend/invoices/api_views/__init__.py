"""The invoice API. Each module holds one part of it; `api_urls.py` routes to them."""

from invoices.api_views.billing import (
    InvoiceFromOpportunityView,
    InvoiceFromTimeEntriesView,
)
from invoices.api_views.comments import (
    InvoiceAttachmentDetailView,
    InvoiceAttachmentView,
    InvoiceCommentDetailView,
    InvoiceCommentView,
)
from invoices.api_views.estimates import (
    EstimateConvertView,
    EstimateDetailView,
    EstimateListView,
    EstimatePDFView,
    EstimateSendView,
)
from invoices.api_views.invoices import (
    InvoiceCancelView,
    InvoiceDetailView,
    InvoiceDuplicateView,
    InvoiceListView,
    InvoiceMarkPaidView,
    InvoicePDFView,
    InvoiceSendView,
    filter_invoices,
)
from invoices.api_views.line_items import (
    InvoiceLineItemDetailView,
    InvoiceLineItemListView,
)
from invoices.api_views.payments import PaymentDetailView, PaymentListView
from invoices.api_views.products import ProductDetailView, ProductListView
from invoices.api_views.recurring import (
    RecurringInvoiceDetailView,
    RecurringInvoiceListView,
    RecurringInvoicePauseView,
)
from invoices.api_views.reports import (
    AgingReportView,
    InvoiceDashboardView,
    RevenueReportView,
)
from invoices.api_views.statements import AccountStatementPDFView, AccountStatementView
from invoices.api_views.templates import (
    InvoiceTemplateDetailView,
    InvoiceTemplateEditorView,
    InvoiceTemplateListView,
)

__all__ = [
    "AccountStatementPDFView",
    "AccountStatementView",
    "AgingReportView",
    "EstimateConvertView",
    "EstimateDetailView",
    "EstimateListView",
    "EstimatePDFView",
    "EstimateSendView",
    "InvoiceAttachmentDetailView",
    "InvoiceAttachmentView",
    "InvoiceCancelView",
    "InvoiceCommentDetailView",
    "InvoiceCommentView",
    "InvoiceDashboardView",
    "InvoiceDetailView",
    "InvoiceDuplicateView",
    "InvoiceFromOpportunityView",
    "InvoiceFromTimeEntriesView",
    "InvoiceLineItemDetailView",
    "InvoiceLineItemListView",
    "InvoiceListView",
    "InvoiceMarkPaidView",
    "InvoicePDFView",
    "InvoiceSendView",
    "InvoiceTemplateDetailView",
    "InvoiceTemplateEditorView",
    "InvoiceTemplateListView",
    "PaymentDetailView",
    "PaymentListView",
    "ProductDetailView",
    "ProductListView",
    "RecurringInvoiceDetailView",
    "RecurringInvoiceListView",
    "RecurringInvoicePauseView",
    "RevenueReportView",
    "filter_invoices",
]

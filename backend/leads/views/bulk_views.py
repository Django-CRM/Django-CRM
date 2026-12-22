"""Bulk edit and bulk delete for leads."""

from rest_framework import serializers

from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkUpdateView,
    bulk_delete_schema,
    bulk_update_schema,
)
from common.utils import LEAD_STATUS
from leads.access import may_delete_lead, visible_leads_qs
from leads.alerts import quiet
from leads.updates import update_lead


class BulkLeadFieldsSerializer(BulkFieldsSerializer):
    status = serializers.ChoiceField(
        # A lead is converted from its page, never by an edit.
        choices=[choice for choice in LEAD_STATUS if choice[0] != "converted"],
        required=False,
    )


class LeadBulkUpdateView(BulkUpdateView):
    visible = staticmethod(visible_leads_qs)
    update = staticmethod(update_lead)
    fields_serializer = BulkLeadFieldsSerializer

    @bulk_update_schema("Leads", "Leads", BulkLeadFieldsSerializer)
    def post(self, request):
        # One alert per lead would flood whoever takes a batch over; the
        # emails still go, as on every other bulk write.
        with quiet():
            return super().post(request)


class LeadBulkDeleteView(BulkDeleteView):
    visible = staticmethod(visible_leads_qs)
    may_delete = staticmethod(may_delete_lead)

    @bulk_delete_schema("Leads")
    def post(self, request):
        return super().post(request)

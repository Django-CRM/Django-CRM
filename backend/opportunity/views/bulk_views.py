"""Bulk edit, bulk delete and "select all" for deals."""

from django.utils import timezone
from rest_framework import serializers

from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkMatchingIdsView,
    BulkUpdateView,
    bulk_delete_schema,
    bulk_matching_ids_schema,
    bulk_update_schema,
)
from opportunity import swagger_params
from opportunity.access import may_delete_deal, visible_deals_qs
from opportunity.models import DealStage
from opportunity.updates import update_deal
from opportunity.views.opportunity_views import deal_list_queryset
from opportunity.workflow import CLOSED_KINDS, OPEN


class BulkDealFieldsSerializer(BulkFieldsSerializer):
    """`stage` is a stage code, looked up in each deal's own pipeline."""

    stage = serializers.CharField(max_length=64, required=False)
    closed_on = serializers.DateField(required=False)

    def validate(self, attrs):
        if "closed_on" in attrs and "stage" not in attrs:
            raise serializers.ValidationError(
                "A closing date goes with a stage to move the deals to."
            )
        return super().validate(attrs)


def move_deal(request, deal, data):
    """`update_deal` plus the board's two rules for a move: a deal closed with
    no date and none of its own is dated today, and a reopened one is no
    longer closed by anybody."""
    kind = None
    if "stage" in data:
        stage = DealStage.objects.filter(
            org=deal.org, pipeline_id=deal.pipeline_id, code=data["stage"]
        ).first()
        kind = stage.kind if stage else None
    if kind in CLOSED_KINDS and "closed_on" not in data and not deal.closed_on:
        data = {**data, "closed_on": timezone.localdate()}
    errors = update_deal(request, deal, data)
    if errors is None and kind == OPEN and deal.closed_by_id:
        deal.closed_by = None
        deal.save()
    return errors


class OpportunityBulkUpdateView(BulkUpdateView):
    visible = staticmethod(visible_deals_qs)
    update = staticmethod(move_deal)
    fields_serializer = BulkDealFieldsSerializer

    @bulk_update_schema("Opportunities", "Opportunities", BulkDealFieldsSerializer)
    def post(self, request):
        return super().post(request)


class OpportunityBulkDeleteView(BulkDeleteView):
    visible = staticmethod(visible_deals_qs)
    may_delete = staticmethod(may_delete_deal)

    @bulk_delete_schema("Opportunities")
    def post(self, request):
        return super().post(request)


class OpportunityBulkMatchingIdsView(BulkMatchingIdsView):
    matching = staticmethod(deal_list_queryset)

    @bulk_matching_ids_schema(
        "Opportunities", swagger_params.opportunity_list_get_params
    )
    def get(self, request):
        return super().get(request)

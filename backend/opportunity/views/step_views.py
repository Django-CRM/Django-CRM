"""Tick a step of a deal's stage, or take the tick back."""

from django.http import Http404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import HasOrgContext
from opportunity.access import get_visible_deal
from opportunity.models import DealStepDone
from opportunity.serializer import DealStepSerializer
from opportunity.steps import steps_of


class DealStepTickSerializer(serializers.Serializer):
    done = serializers.BooleanField()


class DealStepView(APIView):
    """PUT whether one step of the deal's current stage is done. Whoever may
    edit the deal may tick it."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Opportunities"],
        operation_id="opportunities_step_update",
        request=DealStepTickSerializer,
        responses={
            200: inline_serializer(
                name="DealStepsResponse",
                fields={"steps": DealStepSerializer(many=True)},
            )
        },
    )
    def put(self, request, pk, step_id):
        deal = get_visible_deal(request.profile, pk)
        if deal is None or str(step_id) not in {s["id"] for s in steps_of(deal)}:
            raise Http404
        serializer = DealStepTickSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data["done"]:
            DealStepDone.objects.get_or_create(
                deal=deal,
                step=step_id,
                defaults={"org": deal.org, "done_by": request.profile},
            )
        else:
            DealStepDone.objects.filter(deal=deal, step=step_id).delete()
        return Response({"steps": DealStepSerializer(steps_of(deal), many=True).data})

"""``GET /api/leads/outcomes/``: how many leads each person wins and loses."""

from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.money import org_currency
from common.permissions import HasOrgContext, is_org_admin, may_configure
from common.spreadsheet import SpreadsheetError, read_upload
from common.throttles import ImportThrottle
from leads import ad_spend
from leads.models import AdSpend
from leads.outcomes import lead_outcomes
from leads.views.response_views import DAYS_PARAMETER, _days, _people


def _numbers():
    return {
        "won": serializers.IntegerField(),
        "lost": serializers.IntegerField(),
        "win_rate": serializers.IntegerField(allow_null=True),
        "median_seconds_to_win": serializers.IntegerField(allow_null=True),
        "new_leads": serializers.IntegerField(),
    }


def _amount():
    """An amount of `currency`, null without ad spend or with nothing to
    divide it by."""
    return serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True)


class LeadOutcomesView(APIView):
    """Per person: leads won and lost inside the window among those assigned
    to them now, the win rate, the median time from arrival to won, and the
    leads that arrived inside the window.

    Comparing colleagues is an org aggregate, so an admin gets a row for every
    active member and the org's totals, and anyone else gets only their own
    row and no totals.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Leads"],
        operation_id="leads_outcomes",
        parameters=[DAYS_PARAMETER],
        responses={
            200: inline_serializer(
                name="LeadOutcomesResponse",
                fields={
                    "since": serializers.DateField(),
                    "measured_since": serializers.DateField(),
                    "rows": inline_serializer(
                        name="LeadOutcomesRow",
                        many=True,
                        fields={
                            "profile": serializers.UUIDField(),
                            "name": serializers.CharField(),
                            **_numbers(),
                        },
                    ),
                    "totals": inline_serializer(
                        name="LeadOutcomesTotals", allow_null=True, fields=_numbers()
                    ),
                    "campaigns": inline_serializer(
                        name="LeadOutcomesCampaign",
                        many=True,
                        allow_null=True,
                        fields={
                            "campaign": serializers.CharField(),
                            "new_leads": serializers.IntegerField(),
                            "won": serializers.IntegerField(),
                            "lost": serializers.IntegerField(),
                            "win_rate": serializers.IntegerField(allow_null=True),
                            "spend": _amount(),
                            "cost_per_lead": _amount(),
                            "cost_per_win": _amount(),
                        },
                    ),
                    "currency": serializers.CharField(),
                },
            )
        },
    )
    def get(self, request):
        days = _days(request.query_params.get("days"))
        profile = request.profile
        stats = lead_outcomes(
            profile.org, _people(profile), days, totals=is_org_admin(profile)
        )
        return Response(
            {
                "since": stats["since"].isoformat(),
                "measured_since": timezone.localdate(
                    profile.org.lead_outcomes_since
                ).isoformat(),
                "rows": stats["rows"],
                "totals": stats["totals"],
                "campaigns": stats["campaigns"],
                "currency": org_currency(profile.org),
            }
        )


class AdSpendView(APIView):
    """What was paid for ads, for the cost per lead on the Outcomes view."""

    permission_classes = (IsAuthenticated, HasOrgContext)
    parser_classes = (MultiPartParser,)

    def get_throttles(self):
        return [ImportThrottle()] if self.request.method == "POST" else []

    def _org(self, request):
        if not may_configure(request.profile):
            raise PermissionDenied("Only an admin can change ad spend.")
        return request.profile.org

    @extend_schema(
        tags=["Leads"],
        operation_id="leads_ad_spend_import",
        request=inline_serializer(
            name="AdSpendImportRequest", fields={"file": serializers.FileField()}
        ),
        responses=inline_serializer(
            name="AdSpendImportResponse",
            fields={
                "error": serializers.BooleanField(),
                "loaded": serializers.IntegerField(),
            },
        ),
    )
    def post(self, request):
        org = self._org(request)
        try:
            loaded = ad_spend.load(
                org, request.user, read_upload(request, ad_spend.MAX_ROWS)
            )
        except SpreadsheetError as problem:
            return Response({"error": True, "message": str(problem)}, status=400)
        return Response({"error": False, "loaded": loaded})

    @extend_schema(
        tags=["Leads"], operation_id="leads_ad_spend_clear", responses={204: None}
    )
    def delete(self, request):
        AdSpend.objects.filter(org=self._org(request)).delete()
        return Response(status=204)

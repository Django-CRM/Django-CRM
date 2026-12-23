"""Sales expected by month and by person, beside what was won."""

from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce, Round, TruncMonth
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.money import deal_currency, org_currency
from common.permissions import HasOrgContext, is_org_admin
from common.validators import date_param
from opportunity.access import visible_deals_qs
from opportunity.models import Opportunity, stage_kind_q
from opportunity.workflow import CLOSED_KINDS, WON

MONTHS_BACK = 3
MONTHS_AHEAD = 5


class ForecastMoneySerializer(serializers.Serializer):
    """One currency: won, won plus the open deals at their probability, and won
    plus every open deal in full."""

    currency = serializers.CharField()
    won = serializers.DecimalField(max_digits=None, decimal_places=2)
    expected = serializers.DecimalField(max_digits=None, decimal_places=2)
    best_case = serializers.DecimalField(max_digits=None, decimal_places=2)


class ForecastFiguresSerializer(serializers.Serializer):
    won_deals = serializers.IntegerField()
    open_deals = serializers.IntegerField()
    by_currency = ForecastMoneySerializer(many=True)


class ForecastSerializer(serializers.Serializer):
    this_month = serializers.DateField()
    months = inline_serializer(
        "ForecastMonth",
        {"month": serializers.DateField(), "figures": ForecastFiguresSerializer()},
        many=True,
    )
    overdue = ForecastFiguresSerializer()
    no_date = ForecastFiguresSerializer()
    people_month = serializers.DateField()
    people = inline_serializer(
        "ForecastPerson",
        {
            "user": inline_serializer(
                "ForecastUser",
                {"id": serializers.UUIDField(), "name": serializers.CharField()},
                allow_null=True,
            ),
            "figures": ForecastFiguresSerializer(),
        },
        many=True,
    )


def _shift(month, by):
    """The first of the month `by` months from `month`, itself a first."""
    index = month.year * 12 + month.month - 1 + by
    return month.replace(year=index // 12, month=index % 12 + 1)


class _Figures:
    def __init__(self):
        self.won_deals = self.open_deals = 0
        self.money = {}

    def add(self, currency, deals, amount, weighted, won):
        if won:
            self.won_deals += deals
        else:
            self.open_deals += deals
        if amount:
            row = self.money.setdefault(
                currency, dict.fromkeys(("won", "expected", "best_case"), Decimal(0))
            )
            row["won"] += amount if won else 0
            row["expected"] += amount if won else weighted
            row["best_case"] += amount

    @property
    def by_currency(self):
        return [{"currency": c, **self.money[c]} for c in sorted(self.money)]


def _tally(org, won, still_open, *keys):
    """`{key: _Figures}` over two sets of deals, grouped by the fields `keys`."""
    tally = {}
    for deals, is_won in ((won, True), (still_open, False)):
        rows = (
            deals.annotate(code=deal_currency(org))
            .values(*keys, "code")
            .annotate(
                deals=Count("pk"),
                total=Coalesce(Sum("amount"), Decimal(0)),
                weighted=Coalesce(
                    Round(Sum(F("amount") * F("probability") / Decimal("100")), 2),
                    Decimal(0),
                ),
            )
            .order_by()
        )
        for row in rows:
            key = tuple(row[k] for k in keys)
            tally.setdefault(key, _Figures()).add(
                row["code"], row["deals"], row["total"], row["weighted"], is_won
            )
    return tally


class DealForecastView(APIView):
    """What the deals the caller may open should bring in, month by month.

    A deal belongs to the month of its close date, as in goals. An open deal
    whose month has passed cannot be won in it, so it is `overdue` and in no
    month. `people` splits one month by assignee, for an admin only: a member
    may open some of a colleague's deals, so a colleague's row would read as
    their whole forecast and be wrong. A shared deal is whole in each
    assignee's row and once in the month.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        operation_id="opportunities_forecast",
        parameters=[
            OpenApiParameter(
                "month",
                serializers.DateField(),
                description="Any day of the month `people` splits. This month by default.",
            )
        ],
        responses=ForecastSerializer,
    )
    def get(self, request):
        org = request.profile.org
        this_month = timezone.localdate().replace(day=1)
        months = [_shift(this_month, n) for n in range(-MONTHS_BACK, MONTHS_AHEAD + 1)]
        picked = (date_param(request.query_params, "month") or this_month).replace(
            day=1
        )
        if picked not in months:
            raise serializers.ValidationError(
                {"month": "Pick a month the forecast covers."}
            )

        # Over the visible ids, because the member's queryset joins the
        # assignees and a sum over that join counts a deal once for each.
        deals = Opportunity.objects.filter(
            org=org, pk__in=visible_deals_qs(request.profile).values("pk")
        )
        won = deals.filter(stage_kind_q(WON))
        still_open = deals.exclude(stage_kind_q(*CLOSED_KINDS))
        dated = Q(closed_on__gte=months[0], closed_on__lt=_shift(months[-1], 1))
        by_month = _tally(
            org,
            won.filter(dated).annotate(month=TruncMonth("closed_on")),
            still_open.filter(dated, closed_on__gte=this_month).annotate(
                month=TruncMonth("closed_on")
            ),
            "month",
        )
        overdue = _tally(org, won.none(), still_open.filter(closed_on__lt=this_month))
        no_date = _tally(org, won.none(), still_open.filter(closed_on__isnull=True))

        return Response(
            ForecastSerializer(
                {
                    "this_month": this_month,
                    "months": [
                        {"month": m, "figures": by_month.get((m,), _Figures())}
                        for m in months
                    ],
                    "overdue": overdue.get((), _Figures()),
                    "no_date": no_date.get((), _Figures()),
                    "people_month": picked,
                    "people": self._people(org, won, still_open, picked, this_month)
                    if is_org_admin(request.profile)
                    else [],
                }
            ).data
        )

    @staticmethod
    def _people(org, won, still_open, month, this_month):
        inside = Q(closed_on__gte=month, closed_on__lt=_shift(month, 1))
        tally = _tally(
            org,
            won.filter(inside),
            still_open.filter(inside) if month >= this_month else still_open.none(),
            "assigned_to",
            "assigned_to__user__name",
            "assigned_to__user__email",
        )
        home = org_currency(org)

        def order(item):
            (pk, name, email), figures = item
            expected = figures.money.get(home, {}).get("expected", 0)
            return (pk is None, -expected, (name or email or "").lower())

        return [
            {
                "user": {"id": pk, "name": name or email} if pk else None,
                "figures": figures,
            }
            for (pk, name, email), figures in sorted(tally.items(), key=order)
        ]

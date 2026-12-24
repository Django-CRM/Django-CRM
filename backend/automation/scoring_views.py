"""The lead scoring rules API. Admin only, reads included.

    GET    /api/automation/scoring-rules/        the org's rules, and what they may read
    POST   /api/automation/scoring-rules/        create one
    GET    /api/automation/scoring-rules/<id>/   one rule
    PATCH  /api/automation/scoring-rules/<id>/   change it (no PUT)
    DELETE /api/automation/scoring-rules/<id>/   delete it

What a rule does is in `automation.scoring`.
"""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from automation.limits import MAX_POINTS, MAX_SCORING_RULES
from automation.models import ScoringRule
from automation.scoring import ScoringCheck
from automation.views import AutomationCatalogueFieldSerializer, catalogue_field
from common.lookups import get_scoped_or_404
from common.permissions import HasOrgContext, IsOrgAdmin

TAGS = ["Automation"]
CHECKED = ("match", "conditions")


class ScoringRuleSerializer(serializers.ModelSerializer):
    """A scoring rule as an admin edits it."""

    # `context["check"]` is the org's `ScoringCheck`.
    points = serializers.IntegerField(min_value=-MAX_POINTS, max_value=MAX_POINTS)
    problem = serializers.SerializerMethodField(
        help_text="Why the rule is skipped while switched on, or null"
    )

    class Meta:
        model = ScoringRule
        fields = (
            "id",
            "name",
            "match",
            "conditions",
            "points",
            "is_active",
            "problem",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_problem(self, rule) -> str | None:
        errors = self.context["check"].problems(
            {name: getattr(rule, name) for name in CHECKED}
        )
        return next(iter(errors.values()))[0] if errors else None

    def validate_points(self, value):
        if value == 0:
            raise serializers.ValidationError("Enter points other than 0.")
        return value

    def validate(self, attrs):
        # A rule that broke after saving must still be renamed or switched off.
        if (
            self.instance is not None
            and not set(CHECKED) & set(attrs)
            and attrs.get("is_active") is not True
        ):
            return attrs
        check = self.context["check"]
        if not check.scoring_fields:
            raise serializers.ValidationError("Leads are switched off.")
        current = self.instance or ScoringRule()
        errors = check.problems(
            {name: attrs.get(name, getattr(current, name)) for name in CHECKED}
        )
        if errors:
            raise serializers.ValidationError(errors)
        if (
            self.instance is None
            and ScoringRule.objects.filter(org=check.org).count() >= MAX_SCORING_RULES
        ):
            raise serializers.ValidationError(
                f"An organization can have at most {MAX_SCORING_RULES} scoring rules."
            )
        return attrs

    def create(self, validated_data):
        return super().create({**validated_data, "org": self.context["check"].org})


class _View(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext, IsOrgAdmin)

    def context(self, request):
        return {"check": ScoringCheck(request.profile.org)}

    def saved(self, request, rule=None):
        serializer = ScoringRuleSerializer(
            rule,
            data=request.data,
            partial=rule is not None,
            context=self.context(request),
        )
        if not serializer.is_valid():
            return Response(
                {"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST
            )
        serializer.save()
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED if rule is None else status.HTTP_200_OK,
        )


class ScoringRuleListView(_View):
    @extend_schema(
        tags=TAGS,
        operation_id="scoring_rules_list",
        responses={
            200: inline_serializer(
                name="ScoringRuleListResponse",
                fields={
                    "results": ScoringRuleSerializer(many=True),
                    # What a condition may read, as in `automation/catalogue/`.
                    "fields": AutomationCatalogueFieldSerializer(many=True),
                },
            )
        },
    )
    def get(self, request):
        context = self.context(request)
        rules = ScoringRule.objects.filter(org=request.profile.org)
        fields = context["check"].scoring_fields.values()
        return Response(
            {
                "results": ScoringRuleSerializer(
                    rules, many=True, context=context
                ).data,
                "fields": [catalogue_field(spec) for spec in fields],
            }
        )

    @extend_schema(
        tags=TAGS, request=ScoringRuleSerializer, responses={201: ScoringRuleSerializer}
    )
    def post(self, request):
        return self.saved(request)


class ScoringRuleDetailView(_View):
    def get_rule(self, request, pk):
        return get_scoped_or_404(ScoringRule, pk, request.profile.org)

    @extend_schema(tags=TAGS, responses=ScoringRuleSerializer)
    def get(self, request, pk):
        rule = self.get_rule(request, pk)
        return Response(ScoringRuleSerializer(rule, context=self.context(request)).data)

    @extend_schema(
        tags=TAGS, request=ScoringRuleSerializer, responses=ScoringRuleSerializer
    )
    def patch(self, request, pk):
        return self.saved(request, self.get_rule(request, pk))

    @extend_schema(tags=TAGS, responses={204: None})
    def delete(self, request, pk):
        self.get_rule(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

"""The validation rules API. Admin only, reads included.

    GET    /api/automation/validation-rules/        the org's rules
    POST   /api/automation/validation-rules/        create one
    GET    /api/automation/validation-rules/<id>/   one rule
    PATCH  /api/automation/validation-rules/<id>/   change it (no PUT)
    DELETE /api/automation/validation-rules/<id>/   delete it

The editor is built from `automation/catalogue/`. What a rule does is in
`automation.save_rules`.
"""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from automation.models import ValidationRule
from automation.save_rule_serializers import ValidationRuleSerializer
from common.lookups import get_scoped_or_404
from common.permissions import HasOrgContext, IsOrgAdmin

TAGS = ["Automation"]


class _View(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext, IsOrgAdmin)

    def saved(self, request, rule=None):
        serializer = ValidationRuleSerializer(
            rule,
            data=request.data,
            partial=rule is not None,
            context={"org": request.profile.org},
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


class ValidationRuleListView(_View):
    @extend_schema(
        tags=TAGS,
        operation_id="validation_rules_list",
        responses={
            200: inline_serializer(
                name="ValidationRuleListResponse",
                fields={"results": ValidationRuleSerializer(many=True)},
            )
        },
    )
    def get(self, request):
        rules = ValidationRule.objects.filter(org=request.profile.org).select_related(
            "org"
        )
        return Response({"results": ValidationRuleSerializer(rules, many=True).data})

    @extend_schema(
        tags=TAGS,
        request=ValidationRuleSerializer,
        responses={201: ValidationRuleSerializer},
    )
    def post(self, request):
        return self.saved(request)


class ValidationRuleDetailView(_View):
    def get_rule(self, request, pk):
        return get_scoped_or_404(ValidationRule, pk, request.profile.org)

    @extend_schema(tags=TAGS, responses=ValidationRuleSerializer)
    def get(self, request, pk):
        return Response(ValidationRuleSerializer(self.get_rule(request, pk)).data)

    @extend_schema(
        tags=TAGS, request=ValidationRuleSerializer, responses=ValidationRuleSerializer
    )
    def patch(self, request, pk):
        return self.saved(request, self.get_rule(request, pk))

    @extend_schema(tags=TAGS, responses={204: None})
    def delete(self, request, pk):
        self.get_rule(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

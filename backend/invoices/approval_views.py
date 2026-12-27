"""Estimate approvals: the rules, the requests and the decisions."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_field, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.alerts import person_name, tell
from common.models import Profile
from common.permissions import HasOrgContext, is_org_admin, may_configure
from common.validators import uuid_param
from invoices.approvals import (
    STATE_CHOICES,
    EstimateApproval,
    EstimateApprovalRule,
    discount_label,
    fingerprint,
    people_to_ask,
    standing,
)
from invoices.models import Estimate
from invoices.permissions import get_estimate_or_error, has_object_access

QUEUE = "/invoices/approvals"
NOTE_MAX = 2000


def _refuse(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": True, "message": message}, status=code)


class ApproverLabelSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Profile
        fields = ("id", "email")


class EstimateApprovalRuleSerializer(serializers.ModelSerializer):
    approvers = ApproverLabelSerializer(many=True, read_only=True)
    approver_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        write_only=True,
        required=False,
        source="approvers",
        queryset=Profile.objects.none(),
    )
    pending_count = serializers.SerializerMethodField()

    class Meta:
        model = EstimateApprovalRule
        fields = (
            "id",
            "name",
            "min_discount_percent",
            "min_total",
            "currency",
            "approver_role",
            "approvers",
            "approver_ids",
            "is_active",
            "pending_count",
            "created_at",
        )
        extra_kwargs = {
            "min_discount_percent": {
                "min_value": Decimal("0.01"),
                "max_value": Decimal("100"),
            },
            "min_total": {"min_value": Decimal("0.01")},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        org = self.context.get("org")
        if org is not None:
            self.fields[
                "approver_ids"
            ].child_relation.queryset = Profile.objects.filter(org=org, is_app=False)

    def get_pending_count(self, obj) -> int:
        counted = getattr(obj, "pending_total", None)
        if counted is None:
            counted = obj.requests.filter(state="pending").count()
        return counted

    def validate(self, attrs):
        def value(name):
            return attrs.get(name, getattr(self.instance, name, None))

        if value("min_total") is None:
            attrs["currency"] = ""
        elif not value("currency"):
            raise serializers.ValidationError(
                {"currency": "Choose the currency this total is in."}
            )
        return attrs


class ApprovalEstimateSerializer(serializers.Serializer):
    """What an approver needs to decide, who may not be able to open it."""

    id = serializers.UUIDField()
    estimate_number = serializers.CharField()
    title = serializers.CharField()
    status = serializers.CharField()
    account_name = serializers.CharField(allow_null=True)
    total_amount = serializers.CharField()
    currency = serializers.CharField()
    discount_percent = serializers.CharField()
    can_open = serializers.BooleanField()


class EstimateApprovalSerializer(serializers.ModelSerializer):
    """One request as ``context["profile"]`` sees it."""

    estimate = serializers.SerializerMethodField()
    rule = serializers.SerializerMethodField()
    requested_by = ApproverLabelSerializer(read_only=True, allow_null=True)
    approver = ApproverLabelSerializer(read_only=True, allow_null=True)
    is_current = serializers.SerializerMethodField(
        help_text="False once the estimate's prices changed after the request."
    )
    can_act = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()

    class Meta:
        model = EstimateApproval
        fields = (
            "id",
            "state",
            "note",
            "decision_note",
            "decided_at",
            "estimate",
            "rule",
            "requested_by",
            "approver",
            "is_current",
            "can_act",
            "can_cancel",
            "created_at",
        )

    @extend_schema_field(ApprovalEstimateSerializer)
    def get_estimate(self, obj):
        estimate = obj.estimate
        return {
            "id": str(estimate.pk),
            "estimate_number": estimate.estimate_number,
            "title": estimate.title,
            "status": estimate.status,
            "account_name": estimate.account.name if estimate.account else None,
            "total_amount": str(estimate.total_amount),
            "currency": estimate.currency,
            "discount_percent": discount_label(estimate),
            "can_open": has_object_access(self.context["request"], estimate),
        }

    @extend_schema_field(
        inline_serializer(
            "EstimateApprovalRuleRef",
            {"id": serializers.UUIDField(), "name": serializers.CharField()},
        )
    )
    def get_rule(self, obj):
        return {"id": str(obj.rule_id), "name": obj.rule.name}

    def get_is_current(self, obj) -> bool:
        return obj.fingerprint == fingerprint(obj.estimate)

    def get_can_act(self, obj) -> bool:
        profile = self.context["request"].profile
        return (
            obj.state == "pending"
            and obj.requested_by_id != profile.pk
            and obj.can_be_acted_on_by(profile)
            and self.get_is_current(obj)
        )

    def get_can_cancel(self, obj) -> bool:
        profile = self.context["request"].profile
        return obj.state == "pending" and obj.can_be_cancelled_by(profile)


_APPROVALS = inline_serializer(
    "EstimateApprovalList", {"approvals": EstimateApprovalSerializer(many=True)}
)


def _visible(request, rows):
    """The requests this caller may see: an admin all of them, others the ones
    on estimates they can open, the ones they filed and the ones they decide."""
    profile = request.profile
    if is_org_admin(profile):
        return list(rows)
    return [
        a
        for a in rows
        if a.requested_by_id == profile.pk
        or has_object_access(request, a.estimate)
        or a.can_be_acted_on_by(profile)
    ]


def _rows(org):
    return (
        EstimateApproval.objects.filter(org=org)
        .select_related(
            "estimate__account", "rule", "requested_by__user", "approver__user"
        )
        .prefetch_related(
            "rule__approvers", "estimate__line_items", "estimate__assigned_to"
        )
    )


# --- rules ----------------------------------------------------------------


class EstimateApprovalRuleListView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approval_rules_list",
        responses=inline_serializer(
            "EstimateApprovalRuleList",
            {
                "rules": EstimateApprovalRuleSerializer(many=True),
                "totals": inline_serializer(
                    "EstimateApprovalRuleTotals",
                    {
                        "count": serializers.IntegerField(),
                        "active": serializers.IntegerField(),
                        "pending": serializers.IntegerField(),
                    },
                ),
            },
        ),
    )
    def get(self, request):
        rules = list(
            EstimateApprovalRule.objects.filter(org=request.profile.org)
            .annotate(
                pending_total=Count("requests", filter=Q(requests__state="pending"))
            )
            .prefetch_related("approvers__user")
        )
        return Response(
            {
                "rules": EstimateApprovalRuleSerializer(rules, many=True).data,
                "totals": {
                    "count": len(rules),
                    "active": sum(r.is_active for r in rules),
                    "pending": sum(r.pending_total for r in rules),
                },
            }
        )

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approval_rules_create",
        request=EstimateApprovalRuleSerializer,
        responses={201: EstimateApprovalRuleSerializer},
    )
    def post(self, request):
        return _save_rule(request, None)


class EstimateApprovalRuleDetailView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approval_rules_update",
        request=EstimateApprovalRuleSerializer(partial=True),
        responses=EstimateApprovalRuleSerializer,
    )
    def put(self, request, pk):
        return _save_rule(request, pk)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approval_rules_destroy",
        responses={
            200: inline_serializer(
                "EstimateApprovalRuleTurnedOff",
                {
                    "id": serializers.UUIDField(),
                    "is_active": serializers.BooleanField(),
                },
            ),
            204: None,
        },
    )
    def delete(self, request, pk):
        """Delete a rule nobody has used; turn off one that has requests, which
        have to go on naming it."""
        if not may_configure(request.profile):
            return _refuse(ADMIN_ONLY, status.HTTP_403_FORBIDDEN)
        rule = _rule_or_none(request, pk)
        if rule is None:
            return _refuse("Rule not found", status.HTTP_404_NOT_FOUND)
        if rule.requests.exists():
            rule.is_active = False
            rule.save(update_fields=["is_active", "updated_at"])
            return Response({"id": str(rule.pk), "is_active": False})
        rule.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


ADMIN_ONLY = "Only an admin can change approval rules."


def _rule_or_none(request, pk):
    return EstimateApprovalRule.objects.filter(pk=pk, org=request.profile.org).first()


def _save_rule(request, pk):
    """Create a rule, or change the one at ``pk``."""
    if not may_configure(request.profile):
        return _refuse(ADMIN_ONLY, status.HTTP_403_FORBIDDEN)
    org = request.profile.org
    rule = None
    if pk is not None:
        rule = _rule_or_none(request, pk)
        if rule is None:
            return _refuse("Rule not found", status.HTTP_404_NOT_FOUND)
    serializer = EstimateApprovalRuleSerializer(
        rule, data=request.data, partial=rule is not None, context={"org": org}
    )
    if not serializer.is_valid():
        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )
    serializer.save(org=org)
    return Response(
        serializer.data,
        status=status.HTTP_200_OK if rule else status.HTTP_201_CREATED,
    )


# --- requests -------------------------------------------------------------


class EstimateRequestApprovalView(APIView):
    """Ask for every approval an estimate still needs, one per matching rule."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimates_request_approval",
        request=inline_serializer(
            "EstimateApprovalAsk",
            {"note": serializers.CharField(required=False, allow_blank=True)},
        ),
        responses={201: _APPROVALS},
    )
    @transaction.atomic
    def post(self, request, pk):
        # Locked, so two people asking at once make one set of requests.
        estimate, error = get_estimate_or_error(
            request, pk, queryset=Estimate.objects.select_for_update()
        )
        if error:
            return error
        current = standing([estimate], request.profile.org).get(estimate.pk)
        if current is None:
            return _refuse("This estimate does not need approval.")
        open_rules = [
            r["id"] for r in current["rules"] if r["state"] in ("needed", "rejected")
        ]
        if not open_rules:
            return _refuse(
                "This estimate is already approved."
                if current["state"] == "approved"
                else "Approval has already been asked for."
            )

        prices = fingerprint(estimate)
        # What is left pending is about prices the estimate no longer has.
        estimate.approvals.filter(state="pending").exclude(fingerprint=prices).update(
            state="cancelled", decided_at=timezone.now()
        )
        note = str(request.data.get("note") or "").strip()[:NOTE_MAX]
        made, ask = [], {}
        for rule in EstimateApprovalRule.objects.filter(
            pk__in=open_rules
        ).prefetch_related("approvers"):
            approval = EstimateApproval(
                org=request.profile.org,
                estimate=estimate,
                rule=rule,
                fingerprint=prices,
                requested_by=request.profile,
                note=note,
            )
            people = people_to_ask(approval)
            if not people:
                transaction.set_rollback(True)
                return _refuse(
                    f"Nobody else can approve this under the rule {rule.name}. An "
                    "admin can name an approver, or turn the rule off, in Settings."
                )
            approval.save()
            made.append(approval)
            ask.update({p.pk: p for p in people})
        _tell(ask.values(), "approval_requested", made[0], note)
        return Response(
            {
                "approvals": EstimateApprovalSerializer(
                    made, many=True, context={"request": request}
                ).data
            },
            status=status.HTTP_201_CREATED,
        )


_PUSH_WORDS = {
    "approval_requested": "asked you to approve",
    "approval_approved": "approved",
    "approval_rejected": "did not approve",
}


def _tell(people, what, approval, note):
    """In the app now, and by email once this commits. The actor is whoever
    just asked or decided."""
    from invoices.tasks import send_estimate_approval_email

    actor = approval.approver or approval.requested_by
    people = [p for p in people if p.is_active]
    number = approval.estimate.estimate_number
    tell(
        people,
        f"estimate.{what}",
        approval.estimate,
        QUEUE,
        name=number,
        actor=actor,
        data={"note": note, "estimate_number": number},
        push=f"{person_name(actor)} {_PUSH_WORDS[what]} estimate {number}",
    )
    if people:
        args = (str(approval.pk), str(approval.org_id), [str(p.pk) for p in people])
        transaction.on_commit(lambda: send_estimate_approval_email.delay(*args))


class EstimateApprovalListView(APIView):
    """The queue: requests the caller may see, newest first.

    ``state`` is ``pending`` unless given, or ``all``. ``mine=true`` keeps only
    those the caller can decide now. ``estimate`` keeps one estimate's history.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approvals_list",
        responses=_APPROVALS,
    )
    def get(self, request):
        params = request.query_params
        rows = _rows(request.profile.org)
        state = params.get("state") or "pending"
        if state != "all":
            if state not in dict(STATE_CHOICES):
                return _refuse("Unknown state.")
            rows = rows.filter(state=state)
        estimate_id = uuid_param(params, "estimate")
        if estimate_id:
            rows = rows.filter(estimate_id=estimate_id)
        data = EstimateApprovalSerializer(
            _visible(request, rows), many=True, context={"request": request}
        ).data
        if params.get("mine") == "true":
            data = [row for row in data if row["can_act"]]
        return Response({"approvals": data})


class _DecisionView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    def pending_or_error(self, request, pk):
        """The request locked, or why it cannot be moved. One that is missing,
        in another org or hidden from the caller answers the same 404."""
        locked = EstimateApproval.objects.select_for_update().filter(
            pk=pk, org=request.profile.org
        )
        approval = locked.first()
        if approval is None or not _visible(request, [approval]):
            return None, _refuse("Approval not found", status.HTTP_404_NOT_FOUND)
        if approval.state != "pending":
            return None, _refuse(f"This request is already {approval.state}.")
        return approval, None

    def decide(self, request, pk, state, note):
        approval, error = self.pending_or_error(request, pk)
        if error:
            return error
        profile = request.profile
        if not approval.can_be_acted_on_by(profile):
            return _refuse(
                "You are not an approver for this rule.", status.HTTP_403_FORBIDDEN
            )
        if approval.requested_by_id == profile.pk:
            return _refuse(
                "You asked for this approval, so another approver must decide it.",
                status.HTTP_403_FORBIDDEN,
            )
        if approval.fingerprint != fingerprint(approval.estimate):
            return _refuse(
                "The estimate changed after this was asked for. It has to be "
                "asked for again at the new prices.",
                status.HTTP_409_CONFLICT,
            )
        approval.state = state
        approval.approver = profile
        approval.decision_note = note
        approval.decided_at = timezone.now()
        approval.save()
        if approval.requested_by:
            _tell([approval.requested_by], f"approval_{state}", approval, note)
        return self.answer(request, approval)

    def answer(self, request, approval):
        return Response(
            EstimateApprovalSerializer(approval, context={"request": request}).data
        )


class EstimateApprovalApproveView(_DecisionView):
    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approvals_approve",
        request=inline_serializer(
            "EstimateApprovalApprove",
            {"note": serializers.CharField(required=False, allow_blank=True)},
        ),
        responses=EstimateApprovalSerializer,
    )
    @transaction.atomic
    def post(self, request, pk):
        note = str(request.data.get("note") or "").strip()[:NOTE_MAX]
        return self.decide(request, pk, "approved", note)


class EstimateApprovalRejectView(_DecisionView):
    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approvals_reject",
        request=inline_serializer(
            "EstimateApprovalReject", {"reason": serializers.CharField()}
        ),
        responses=EstimateApprovalSerializer,
    )
    @transaction.atomic
    def post(self, request, pk):
        reason = str(request.data.get("reason") or "").strip()[:NOTE_MAX]
        if not reason:
            return _refuse("Say why, so they know what to change.")
        return self.decide(request, pk, "rejected", reason)


class EstimateApprovalCancelView(_DecisionView):
    @extend_schema(
        tags=["Estimates"],
        operation_id="estimate_approvals_cancel",
        request=None,
        responses=EstimateApprovalSerializer,
    )
    @transaction.atomic
    def post(self, request, pk):
        approval, error = self.pending_or_error(request, pk)
        if error:
            return error
        if not approval.can_be_cancelled_by(request.profile):
            return _refuse(
                "Only the person who asked, or an admin, can withdraw this.",
                status.HTTP_403_FORBIDDEN,
            )
        approval.state = "cancelled"
        approval.decided_at = timezone.now()
        approval.save()
        return self.answer(request, approval)

"""`/api/profile/email-log/`: your private address that logs your own email.

Self-scoped, and on the credential deny-list in `common/scopes.py`. What
arrives at the address is handled by `cases.inbound.personal`.
"""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.inbound.generated import generated_domain
from cases.inbound.personal import address_of, replace_address
from common.audit_log import audit_log
from common.permissions import HasOrgContext

PROBLEMS = ("not_owner", "no_match")

_STATE = inline_serializer(
    name="EmailLogAddressResponse",
    fields={
        "available": serializers.BooleanField(
            help_text="Whether this server can receive email for you."
        ),
        "address": serializers.CharField(allow_null=True),
        "last_received_at": serializers.DateTimeField(allow_null=True),
        "last_problem": serializers.ChoiceField(
            choices=[*PROBLEMS, "other"],
            allow_null=True,
            help_text="Why the last email was not logged; null when it was.",
        ),
    },
)


def _state(mailbox):
    last = mailbox and mailbox.email_messages.order_by("-created_at").first()
    problem = None
    if last and last.drop_reason:
        problem = last.drop_reason if last.drop_reason in PROBLEMS else "other"
    return {
        "available": bool(generated_domain()),
        "address": mailbox.address if mailbox else None,
        "last_received_at": last.created_at if last else None,
        "last_problem": problem,
    }


class EmailLogAddressView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Email log"],
        operation_id="email_log_address",
        responses={200: _STATE},
    )
    def get(self, request):
        return Response(_state(address_of(request.profile)))

    @extend_schema(
        tags=["Email log"],
        operation_id="email_log_address_create",
        description="Make your address, or replace it. A replaced one stops working.",
        request=None,
        responses={201: _STATE},
    )
    def post(self, request):
        replaced = address_of(request.profile) is not None
        mailbox = generated_domain() and replace_address(request.profile)
        if not mailbox:
            return Response(
                {"error": True, "message": "This server cannot make an address."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        audit_log.email_log(
            "EMAIL_LOG_REPLACED" if replaced else "EMAIL_LOG_ENABLED",
            request.user,
            request.profile.org,
            request,
        )
        return Response(_state(mailbox), status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=["Email log"],
        operation_id="email_log_address_remove",
        responses={200: _STATE},
    )
    def delete(self, request):
        mailbox = address_of(request.profile)
        if mailbox:
            mailbox.delete()
            audit_log.email_log(
                "EMAIL_LOG_DISABLED", request.user, request.profile.org, request
            )
        return Response(_state(None))

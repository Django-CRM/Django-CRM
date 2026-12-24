"""Delete your own account, and take that back within 30 days.

The rules are in `common.account_deletion`.
"""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from common import account_deletion
from common.views.auth_views import (
    MagicLinkVerifyCodeResponseSerializer,
    signed_in_response,
)


class AccountDeletionRequestSerializer(serializers.Serializer):
    confirm = serializers.CharField(
        help_text=f"The word {account_deletion.CONFIRMATION}, typed by the person."
    )
    delete_org_ids = serializers.ListField(
        child=serializers.UUIDField(),
        default=list,
        help_text=(
            "Every organization to delete with the account: all those whose "
            "`outcome` is `delete`, and any the person chose where it is `choose`."
        ),
    )

    def validate_confirm(self, value):
        if value != account_deletion.CONFIRMATION:
            raise serializers.ValidationError(
                f"Type {account_deletion.CONFIRMATION} to confirm."
            )
        return value


_ERROR = inline_serializer(
    name="AccountDeletionError", fields={"error": serializers.CharField()}
)


class AccountDeletionView(APIView):
    """A person's own session only: no API key or access token gets here, and
    no organization is needed, so an account that has none can be deleted."""

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _refusal(self, request):
        if request.user.is_superuser or request.user.is_staff:
            return Response(
                {
                    "error": "This account runs the server, so it can only be "
                    "removed there."
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return None

    @extend_schema(
        tags=["auth"],
        description="What deleting your account would mean for each organization.",
        responses={
            200: inline_serializer(
                name="AccountDeletionPlan",
                fields={
                    "grace_days": serializers.IntegerField(),
                    "organizations": inline_serializer(
                        name="AccountDeletionOrg",
                        fields={
                            "id": serializers.UUIDField(),
                            "name": serializers.CharField(),
                            "other_members": serializers.IntegerField(),
                            "outcome": serializers.ChoiceField(
                                choices=account_deletion.OUTCOMES
                            ),
                        },
                        many=True,
                    ),
                },
            ),
            403: _ERROR,
        },
    )
    def get(self, request):
        refusal = self._refusal(request)
        if refusal:
            return refusal
        return Response(
            {
                "grace_days": account_deletion.GRACE_DAYS,
                "organizations": [
                    {
                        "id": str(row["profile"].org_id),
                        "name": row["profile"].org.name or "",
                        "other_members": row["members"],
                        "outcome": row["outcome"],
                    }
                    for row in account_deletion.plan(request.user)
                ],
            }
        )

    @extend_schema(
        tags=["auth"],
        description=(
            "Deactivate your account now and delete it after 30 days. Signs you "
            "out everywhere."
        ),
        request=AccountDeletionRequestSerializer,
        responses={
            200: inline_serializer(
                name="AccountDeletionResponse",
                fields={"delete_at": serializers.DateTimeField()},
            ),
            403: _ERROR,
            409: _ERROR,
        },
    )
    def post(self, request):
        refusal = self._refusal(request)
        if refusal:
            return refusal
        body = AccountDeletionRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            user = account_deletion.request_deletion(
                request.user, body.validated_data["delete_org_ids"], request
            )
        except account_deletion.CannotDelete as exc:
            return Response({"error": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response({"delete_at": account_deletion.delete_at(user).isoformat()})


class AccountRestoreView(APIView):
    """Anonymous by design: a deactivated person has no session. The signed
    token, handed out by a sign-in that succeeded, is the credential."""

    authentication_classes: list = []
    permission_classes: list = []

    @extend_schema(
        tags=["auth"],
        description="Take back an account deletion, and sign in.",
        request=inline_serializer(
            name="AccountRestoreRequest",
            fields={"restore_token": serializers.CharField()},
        ),
        responses={200: MagicLinkVerifyCodeResponseSerializer, 400: _ERROR},
    )
    def post(self, request):
        token = request.data.get("restore_token")
        if not isinstance(token, str) or not token:
            return Response(
                {"error": "restore_token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            user = account_deletion.restore(token, request)
        except account_deletion.CannotRestore as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return signed_in_response(user, request)

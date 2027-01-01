"""Customer portal sign-in. Passwordless, per-org, and enumeration-safe.

Modelled on `MagicLinkRequestView` in `auth_views.py`, deliberately not sharing
its table. See `common.models.PortalLoginToken` for why.

The org comes from the URL and never from anything the caller holds, and an
attempt only ever resolves Contact rows in that one org. That is what stops one
tenant's sign-in page disclosing that a visitor is also a customer of another:
`Contact` is one row per org (`unique_contact_email_per_org`), so the same
address in two orgs is two unrelated relationships and must stay that way.
"""

import functools
import secrets

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from common.models import Org, PortalLoginToken
from common.portal_auth import mint_portal_token
from common.request_meta import client_ip
from common.tasks import set_rls_context, start_portal_login
from common.throttles import (
    FirstRefusalThrottleMixin,
    PortalLoginIPThrottle,
    PortalLoginOrgThrottle,
)
from contacts.models import Contact

MAX_CODE_ATTEMPTS = 5

# One sentence for every outcome. A different message, a different status code,
# or a different amount of work done all leak the same fact: whether this
# address is a customer of this org.
GENERIC_MESSAGE = "If this email is valid, you will receive a sign-in code."


@functools.cache
def _no_code():
    return make_password(secrets.token_hex(16))


class PortalLoginRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PortalLoginVerifySerializer(serializers.Serializer):
    """The email the code was sent to, and the code.

    Keyed on the email rather than on an opaque row id because that is all the
    customer has: they are reading six digits off their phone.
    """

    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)


class PortalLoginRequestView(FirstRefusalThrottleMixin, APIView):
    """Mint and email a one-time sign-in code, if the caller is a contact here.

    The throttles answer 429 before the org or the email is looked at, so a
    throttled response reveals neither.
    """

    permission_classes = []
    authentication_classes = []
    throttle_classes = [PortalLoginIPThrottle, PortalLoginOrgThrottle]

    @extend_schema(
        request=PortalLoginRequestSerializer,
        responses={
            200: inline_serializer(
                name="PortalLoginCodeSentResponse",
                fields={"message": serializers.CharField()},
            )
        },
    )
    def post(self, request, org_id):
        generic = Response({"message": GENERIC_MESSAGE}, status=status.HTTP_200_OK)

        payload = PortalLoginRequestSerializer(data=request.data)
        if not payload.is_valid():
            return generic

        # A worker looks the contact up: done here, the time the answer takes
        # would say whether there is one.
        start_portal_login.delay(
            str(org_id), payload.validated_data["email"], client_ip(request)
        )
        return generic


class PortalLoginVerifyView(APIView):
    """Exchange an emailed sign-in code for portal access."""

    permission_classes = []
    authentication_classes = []

    def _redeem_code(self, org, email, code):
        """Find this contact's live code and check it.

        `org` is part of every lookup on purpose: the same address in two orgs
        is two unrelated relationships, so a code minted by one tenant must not
        resolve at another tenant's endpoint.

        `select_for_update` matches the internal magic-link flow: without it two
        concurrent guesses can both read the same `attempts` value and the
        lockout counts one.

        A wrong code burns an attempt, and the row is retired entirely once the
        limit is reached, because six digits are guessable if guesses are free.
        """
        contact = Contact.objects.filter(
            org=org, email__iexact=email, is_active=True
        ).first()
        # No early answer without a contact or a live code: checking a code is
        # slow, and a quick refusal would say there was none to check.
        token_obj = (
            PortalLoginToken.objects.select_for_update()
            .filter(
                contact=contact,
                org=org,
                is_used=False,
                expires_at__gt=timezone.now(),
            )
            .order_by("-created_at")
            .first()
            if contact is not None
            else None
        )
        if token_obj is None:
            check_password(code, _no_code())
            return None

        if not check_password(code, token_obj.code_hash):
            token_obj.attempts = (token_obj.attempts or 0) + 1
            if token_obj.attempts >= MAX_CODE_ATTEMPTS:
                token_obj.is_used = True
                token_obj.used_at = timezone.now()
            token_obj.save(update_fields=["attempts", "is_used", "used_at"])
            return None

        return token_obj

    @extend_schema(
        request=PortalLoginVerifySerializer,
        responses={
            200: inline_serializer(
                name="PortalLoginVerifyResponse",
                fields={
                    "access_token": serializers.CharField(),
                    "contact": inline_serializer(
                        name="PortalLoginContact",
                        fields={
                            "id": serializers.CharField(),
                            "name": serializers.CharField(),
                            "email": serializers.CharField(),
                        },
                    ),
                    "org": inline_serializer(
                        name="PortalLoginOrg",
                        fields={
                            "id": serializers.CharField(),
                            "name": serializers.CharField(),
                        },
                    ),
                },
            )
        },
    )
    def post(self, request, org_id):
        invalid = Response(
            {"error": "That code is not valid any more. Request a new one."},
            status=status.HTTP_400_BAD_REQUEST,
        )

        payload = PortalLoginVerifySerializer(data=request.data)
        if not payload.is_valid():
            return invalid

        org = Org.objects.filter(id=org_id, is_active=True).first()
        if org is None:
            return invalid

        set_rls_context(str(org.id))

        data = payload.validated_data
        with transaction.atomic():
            token_obj = self._redeem_code(org, data["email"], data["code"])
            if token_obj is None:
                return invalid

            # Re-read the contact rather than trusting the FK on a row minted
            # ten minutes ago: it may have been deactivated in between.
            contact = Contact.objects.filter(
                id=token_obj.contact_id, org=org, is_active=True
            ).first()
            if contact is None:
                return invalid

            token_obj.is_used = True
            token_obj.used_at = timezone.now()
            token_obj.save(update_fields=["is_used", "used_at"])

        return Response(
            {
                "access_token": mint_portal_token(contact),
                "contact": {
                    "id": str(contact.id),
                    "name": f"{contact.first_name} {contact.last_name}".strip(),
                    "email": contact.email,
                },
                "org": {"id": str(org.id), "name": org.name or ""},
            },
            status=status.HTTP_200_OK,
        )

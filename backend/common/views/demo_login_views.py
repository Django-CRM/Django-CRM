"""One-click sign-in to the demo account, for a developer's own machine only."""

import ipaddress

from django.conf import settings
from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework.views import APIView

from common.models import User
from common.views.auth_views import signed_in_response


def demo_login_allowed(request):
    """Whether this server signs `request` in without a credential.

    Reads REMOTE_ADDR, not `client_ip`: the question is who opened the
    connection, and a forwarded address is something a caller can write.
    """
    if not (settings.DEBUG and settings.IS_DEV_ENV and settings.DEMO_LOGIN_EMAIL):
        return False
    try:
        return ipaddress.ip_address(request.META.get("REMOTE_ADDR", "")).is_loopback
    except ValueError:
        return False


class DemoLoginView(APIView):
    """Sign in as `DEMO_LOGIN_EMAIL`. The account is never taken from the request."""

    permission_classes = []
    authentication_classes = []

    @extend_schema(exclude=True)
    def post(self, request):
        if not demo_login_allowed(request):
            raise Http404
        user = User.objects.filter(
            email=settings.DEMO_LOGIN_EMAIL, is_active=True, is_superuser=False
        ).first()
        if user is None:
            raise Http404
        return signed_in_response(user, request)

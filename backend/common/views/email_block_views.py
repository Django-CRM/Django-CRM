"""How an address gets on the no-email list from outside: the unsubscribe link,
and the bounces and spam reports Amazon SES publishes."""

import json
import logging

from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.inbound.sns import (
    SNSVerificationError,
    confirm_subscription,
    verify_sns_message,
)
from common.email_blocks import block, read_unsubscribe_token
from common.models import EmailBlock

logger = logging.getLogger(__name__)


# CSRF-exempt, and GET changes nothing, as in `unsubscribe_daily_email`.
@csrf_exempt
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def unsubscribe_email(request, token):
    found = read_unsubscribe_token(token)
    if not found:
        raise Http404
    org, digest = found
    mine = {"digest": digest, "org": org, "reason": EmailBlock.UNSUBSCRIBED}
    if request.method == "POST":
        if request.POST.get("again"):
            EmailBlock.objects.filter(**mine).delete()
        else:
            EmailBlock.objects.get_or_create(**mine)
    return render(
        request,
        "email_unsubscribe.html",
        {"org": org, "done": EmailBlock.objects.filter(**mine).exists()},
    )


def _report(event):
    """``(reason, recipients)`` of an SES event, or None for one to ignore."""
    # Event publishing names it `eventType`, feedback notifications the other.
    kind = event.get("eventType") or event.get("notificationType")
    if kind == "Bounce":
        bounce = event.get("bounce") or {}
        # Anything else, such as a full mailbox, can pass.
        if bounce.get("bounceType") == "Permanent":
            return EmailBlock.BOUNCED, bounce.get("bouncedRecipients")
    elif kind == "Complaint":
        complaint = event.get("complaint") or {}
        if complaint.get("complaintFeedbackType") != "not-spam":
            return EmailBlock.COMPLAINED, complaint.get("complainedRecipients")
    return None


def _object(text):
    try:
        value = json.loads(text or "{}")
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


class EmailEventsView(APIView):
    """`POST /api/public/email/events/`, which an SNS topic calls.

    Anybody can reach it, so it believes a message only when SNS signed it and
    it came from exactly `EMAIL_EVENTS_TOPIC_ARN`. Empty, it answers 404."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(exclude=True)
    def post(self, request):
        topic = settings.EMAIL_EVENTS_TOPIC_ARN
        if not topic:
            raise Http404
        payload = _object(request.body)
        if payload is None:
            return Response({"ok": False}, status=400)
        try:
            verify_sns_message(payload)
        except SNSVerificationError as exc:
            logger.warning("SNS verification failed for email events: %s", exc)
            return Response({"ok": False}, status=403)
        if payload.get("TopicArn") != topic:
            return Response({"ok": False}, status=403)

        if payload.get("Type") == "SubscriptionConfirmation":
            confirm_subscription(payload)
        elif payload.get("Type") == "Notification":
            reported = _report(_object(payload.get("Message")) or {})
            if reported:
                reason, people = reported
                for person in people or ():
                    block(person.get("emailAddress"), reason)
        return Response({"ok": True})

import logging
import re

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.utils.html import escape

from accounts.models import Account, AccountEmail, AccountEmailLog
from common.email_blocks import make_optional
from common.links import frontend_url
from common.models import Profile
from common.tasks import set_rls_context

logger = logging.getLogger(__name__)

# The body is the sender's own HTML with these two placeholders, and nothing
# else in it is interpreted. It must never go through Django's `Template`:
# that ran any tag a member typed on the shared worker, where a few nested
# `{% for %}` loops in a short body could keep it busy for days.
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(name|email)\s*\}\}")


def _fill_placeholders(body, values):
    return _PLACEHOLDER_RE.sub(lambda m: escape(values[m.group(1)]), body)


@shared_task
def send_email(email_obj_id, org_id):
    set_rls_context(org_id)
    try:
        email_obj = AccountEmail.objects.get(id=email_obj_id)
    except AccountEmail.DoesNotExist:
        logger.error("AccountEmail id=%s not found, skipping task.", email_obj_id)
        return
    else:
        contacts = email_obj.recipients.all()
        for contact_obj in contacts:
            if not AccountEmailLog.objects.filter(
                email=email_obj, contact=contact_obj, is_sent=True
            ).exists():
                context_data = {
                    "email": contact_obj.email if contact_obj.email else "",
                    "name": (
                        contact_obj.first_name
                        if contact_obj.first_name
                        else (
                            "" + " " + contact_obj.last_name
                            if contact_obj.last_name
                            else ""
                        )
                    ),
                }
                try:
                    html_content = _fill_placeholders(
                        email_obj.message_body or "", context_data
                    )
                    subject = email_obj.message_subject
                    # Always the server's address. `email_obj.from_email` came
                    # from the caller until 1.14.7, so older rows may hold any
                    # address the mail provider would accept.
                    msg = EmailMessage(
                        subject,
                        html_content,
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        to=[
                            contact_obj.email,
                        ],
                    )
                    msg.content_subtype = "html"
                    make_optional(msg, email_obj.org)
                    res = msg.send()
                    if res:
                        email_obj.rendered_message_body = html_content
                        email_obj.save()
                        AccountEmailLog.objects.create(
                            email=email_obj, contact=contact_obj, is_sent=True
                        )
                except Exception:
                    logger.exception(
                        "Account mail %s failed to send to contact %s.",
                        email_obj.id,
                        contact_obj.id,
                    )


@shared_task
def send_email_to_assigned_user(recipients, account_id, org_id):
    """Send Mail To Users When they are assigned to an account"""
    set_rls_context(org_id)
    account = Account.objects.filter(id=account_id).first()
    if not account:
        return
    created_by = account.created_by

    for profile_id in recipients:
        recipients_list = []
        profile = Profile.objects.filter(id=profile_id, is_active=True).first()
        if profile:
            recipients_list.append(profile.user.email)
            context = {}
            context["url"] = frontend_url(f"/accounts/{account.id}")
            context["user"] = profile.user
            context["account"] = account
            context["created_by"] = created_by
            subject = "Assigned an account for you."
            html_content = render_to_string(
                "assigned_to/account_assigned.html", context=context
            )

            msg = EmailMessage(subject, html_content, to=recipients_list)
            msg.content_subtype = "html"
            msg.send()

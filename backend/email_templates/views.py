"""`/api/email-templates/`: emails people send often.

The list takes `lead` or `contact` and then carries each template filled in
for that person, so a client can open the mail app straight from it.
"""

from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.inbound.generated import generated_domain
from cases.inbound.personal import address_of
from common.modules import module_is_available, module_off_response
from common.permissions import HasOrgContext, may_configure
from common.token_access import from_token, require_token_scopes
from common.validators import uuid_param
from contacts.access import visible_contacts_qs
from email_templates.fields import FIELDS, contact_values, lead_values
from email_templates.models import EmailTemplate
from email_templates.serializers import EmailTemplateSerializer
from leads.access import visible_leads_qs

_LIST = inline_serializer(
    name="EmailTemplateListResponse",
    fields={
        "results": EmailTemplateSerializer(many=True),
        "fields": inline_serializer(
            name="EmailTemplateField",
            fields={
                "token": serializers.CharField(),
                "resolves": serializers.CharField(),
            },
            many=True,
        ),
        "can_share": serializers.BooleanField(),
        "log_address": serializers.CharField(
            allow_null=True,
            help_text="Your email log address, to copy (Bcc) on what you send.",
        ),
    },
)


def _log_address(profile):
    """Only for a signed-in person: a token never learns the address."""
    if from_token() or not generated_domain():
        return None
    mailbox = address_of(profile)
    return mailbox.address if mailbox else None


def visible_templates(profile):
    return EmailTemplate.objects.filter(
        Q(owner__isnull=True) | Q(owner=profile), org=profile.org
    )


def _lead(profile, pk):
    lead = get_object_or_404(visible_leads_qs(profile), pk=pk)
    return lead.email, lead_values(lead, profile)


def _contact(profile, pk):
    people = visible_contacts_qs(profile).select_related("account")
    contact = get_object_or_404(people, pk=pk)
    return contact.email, contact_values(contact, profile)


class EmailTemplateListView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Email templates"],
        parameters=[
            OpenApiParameter(
                name,
                OpenApiTypes.UUID,
                description=f"Fill each template in for this {name}.",
            )
            for name in ("lead", "contact")
        ],
        responses={200: _LIST},
    )
    def get(self, request):
        profile = request.profile
        lead = uuid_param(request.query_params, "lead")
        contact = uuid_param(request.query_params, "contact")
        if lead and contact:
            raise ValidationError({"contact": ["Ask for a lead or a contact."]})
        person = None
        if lead:
            require_token_scopes("leads:read")
            if not module_is_available(profile.org, "leads"):
                return module_off_response(profile.org, "leads")
            person = _lead(profile, lead)
        elif contact:
            require_token_scopes("contacts:read")
            person = _contact(profile, contact)
        rows = EmailTemplateSerializer(
            visible_templates(profile),
            many=True,
            context={"profile": profile, "person": person},
        )
        return Response(
            {
                "results": rows.data,
                "fields": [{"token": f"%{n}%", "resolves": what} for n, what in FIELDS],
                "can_share": may_configure(profile),
                "log_address": _log_address(profile),
            }
        )

    @extend_schema(
        tags=["Email templates"],
        request=EmailTemplateSerializer,
        responses={201: EmailTemplateSerializer},
    )
    def post(self, request):
        serializer = EmailTemplateSerializer(
            data=request.data, context={"profile": request.profile}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class EmailTemplateDetailView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    def _editable(self, request, pk):
        """Somebody else's own template is a 404, like a missing one."""
        template = visible_templates(request.profile).filter(pk=pk).first()
        if template is None:
            raise Http404
        if template.owner_id is None and not may_configure(request.profile):
            raise PermissionDenied("Only admins can change a shared template.")
        return template

    @extend_schema(
        tags=["Email templates"],
        request=EmailTemplateSerializer,
        responses={200: EmailTemplateSerializer},
    )
    def patch(self, request, pk):
        serializer = EmailTemplateSerializer(
            self._editable(request, pk),
            data=request.data,
            partial=True,
            context={"profile": request.profile},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(tags=["Email templates"], responses={204: None})
    def delete(self, request, pk):
        self._editable(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

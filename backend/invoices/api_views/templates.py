"""How an invoice PDF looks."""

from django.db.models import Count
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext, may_admin
from invoices.api_views.schemas import _MESSAGE, _page, _saved
from invoices.models import InvoiceTemplate
from invoices.serializer import (
    InvoiceTemplateCreateSerializer,
    InvoiceTemplateListSerializer,
    InvoiceTemplateSerializer,
)


def _forbid_non_admin_template(
    request, message="Only an administrator can change invoice templates."
):
    """Return a 403 Response for non-admins, or None to allow.

    Invoice templates are org-wide shared config: every member reads the
    catalogue (to see how their invoices look), but changing a template: its
    colours, its default flag, its raw HTML/CSS, affects everyone in the org
    and drives the server-side PDF render. So writes (create/update/delete) are
    admin-only, while the catalogue read stays open. Role is derived from
    ``request.profile``, never the request body.

    ``message`` is a parameter because one read is admin-only too: fetching a
    template's raw markup for the editor. That is the same rule for the same
    reason, so it is the same gate rather than a second copy of the role check
    that could drift away from this one.
    """
    if not may_admin(request):
        return Response(
            {"error": True, "message": message},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


_TEMPLATE_SAVED = _saved(
    "InvoiceTemplateSaved", "template", InvoiceTemplateListSerializer()
)


class InvoiceTemplateListView(APIView, CappedLimitOffsetPagination):
    """List and create invoice templates"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoice Templates"],
        operation_id="templates_list",
        responses=_page(
            "InvoiceTemplatePage", InvoiceTemplateListSerializer(many=True)
        ),
    )
    def get(self, request):
        queryset = (
            InvoiceTemplate.objects.filter(org=request.profile.org)
            .annotate(used_on_invoices_count=Count("invoices"))
            .order_by("-is_default", "name")
        )

        results = self.paginate_queryset(queryset, request, view=self)
        return Response(
            {
                "count": self.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": InvoiceTemplateListSerializer(results, many=True).data,
            }
        )

    @extend_schema(
        tags=["Invoice Templates"],
        operation_id="templates_create",
        request=InvoiceTemplateCreateSerializer,
        responses={201: _TEMPLATE_SAVED},
    )
    def post(self, request):
        denied = _forbid_non_admin_template(request)
        if denied:
            return denied

        serializer = InvoiceTemplateCreateSerializer(
            data=request.data, context={"request": request}
        )
        if serializer.is_valid():
            template = serializer.save()
            return Response(
                {
                    "error": False,
                    "message": "Template created",
                    "template": InvoiceTemplateListSerializer(template).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class InvoiceTemplateDetailView(APIView):
    """Retrieve, update, and delete an invoice template"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    def get_object(self, pk):
        return InvoiceTemplate.objects.filter(
            id=pk, org=self.request.profile.org
        ).first()

    @extend_schema(
        tags=["Invoice Templates"],
        operation_id="templates_retrieve",
        responses=InvoiceTemplateListSerializer,
    )
    def get(self, request, pk):
        template = self.get_object(pk)
        if not template:
            return Response(
                {"error": True, "message": "Template not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        # Safe serializer only, never returns the raw template_html/css.
        return Response(InvoiceTemplateListSerializer(template).data)

    @extend_schema(
        tags=["Invoice Templates"],
        operation_id="templates_update",
        request=InvoiceTemplateCreateSerializer(partial=True),
        responses=_TEMPLATE_SAVED,
    )
    def put(self, request, pk):
        denied = _forbid_non_admin_template(request)
        if denied:
            return denied

        template = self.get_object(pk)
        if not template:
            return Response(
                {"error": True, "message": "Template not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = InvoiceTemplateCreateSerializer(
            template, data=request.data, partial=True, context={"request": request}
        )
        if serializer.is_valid():
            template = serializer.save()
            return Response(
                {
                    "error": False,
                    "message": "Template updated",
                    "template": InvoiceTemplateListSerializer(template).data,
                }
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @extend_schema(
        tags=["Invoice Templates"],
        operation_id="templates_destroy",
        responses={200: _MESSAGE},
    )
    def delete(self, request, pk):
        denied = _forbid_non_admin_template(request)
        if denied:
            return denied

        template = self.get_object(pk)
        if not template:
            return Response(
                {"error": True, "message": "Template not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        template.delete()
        return Response(
            {"error": False, "message": "Template deleted"},
            status=status.HTTP_200_OK,
        )


class InvoiceTemplateEditorView(APIView):
    """The only endpoint that returns a template's raw ``template_html``/``css``.

    Every other read path uses ``InvoiceTemplateListSerializer``, which reports
    booleans and a byte count in place of the markup, because that markup is
    org-authored HTML/CSS that WeasyPrint renders into a PDF server-side: the
    moment either field lands in a browser DOM, a PDF setting becomes stored
    XSS.

    An editor still has to load what it is editing, and it could not: the edit
    form had no way to pre-fill the two fields it exists to change, so opening
    it and saving silently blanked them. Serving the markup from its own
    admin-only route keeps that fix out of the detail response every member
    reads. A client must bind these two fields to a ``<textarea>`` value and
    never to ``{@html}``.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoice Templates"],
        operation_id="templates_editor_retrieve",
        responses=InvoiceTemplateSerializer,
    )
    def get(self, request, pk):
        # Role first, so the 403 does not depend on whether the id exists.
        denied = _forbid_non_admin_template(
            request,
            "Only an administrator can view invoice template markup.",
        )
        if denied:
            return denied

        template = InvoiceTemplate.objects.filter(
            id=pk, org=request.profile.org
        ).first()
        if not template:
            return Response(
                {"error": True, "message": "Template not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(InvoiceTemplateSerializer(template).data)

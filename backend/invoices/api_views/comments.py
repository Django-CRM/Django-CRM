"""Comments and files on an invoice."""

from django.contrib.contenttypes.models import ContentType
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.lookups import get_on_visible_record_or_404
from common.models import Attachments, Comment
from common.permissions import HasOrgContext, is_org_admin
from common.serializer import AttachmentsSerializer, CommentSerializer
from common.utils import create_attachment
from invoices.api_views.schemas import _COMMENT_SAVED, _MESSAGE, _saved
from invoices.models import Invoice
from invoices.permissions import get_invoice_or_error, visible_invoices_qs


class InvoiceCommentView(APIView):
    """Manage comments on an invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoice Comments"],
        operation_id="comments_create",
        request=inline_serializer(
            "InvoiceCommentRequest", {"comment": serializers.CharField()}
        ),
        responses={201: _COMMENT_SAVED},
    )
    def post(self, request, invoice_id):
        invoice, error = get_invoice_or_error(request, invoice_id)
        if error:
            return error

        comment_text = request.data.get("comment")
        if not comment_text:
            return Response(
                {"error": True, "message": "Comment text required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        invoice_content_type = ContentType.objects.get_for_model(Invoice)
        comment = Comment.objects.create(
            content_type=invoice_content_type,
            object_id=invoice.id,
            comment=comment_text,
            commented_by=request.profile,
            org=request.profile.org,
        )

        return Response(
            {
                "error": False,
                "message": "Comment added",
                "comment": CommentSerializer(comment).data,
            },
            status=status.HTTP_201_CREATED,
        )


class InvoiceCommentDetailView(APIView):
    """Update or delete a comment on an invoice.

    The comment is found through its invoice: only a comment on an invoice,
    in the caller's org, on an invoice the caller may open. Anything else (a
    missing id, another module's comment, a comment on an invoice this
    caller cannot open) is the same 404, so the answer says nothing about
    which ids exist. Among callers who can read the invoice, only the
    comment's author or an admin may change it (403).
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    def _resolve(self, request, pk):
        """``(comment, None)``, or ``(None, response)`` with the 403. A comment
        the caller may not reach raises the same 404 as a missing id."""
        comment = get_on_visible_record_or_404(
            Comment,
            pk,
            request.profile.org,
            visible_invoices_qs(request.profile),
        )
        if comment.commented_by_id != request.profile.id and not is_org_admin(
            request.profile
        ):
            return None, Response(
                {"error": True, "message": "Permission denied"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return comment, None

    @extend_schema(
        tags=["Invoice Comments"],
        operation_id="comments_update",
        request=inline_serializer(
            "InvoiceCommentUpdateRequest",
            {"comment": serializers.CharField(required=False)},
        ),
        responses=_COMMENT_SAVED,
    )
    def put(self, request, pk):
        comment, error = self._resolve(request, pk)
        if error:
            return error

        # The create path refuses an empty comment; an edit may not make one.
        text = request.data.get("comment", comment.comment)
        if not text:
            return Response(
                {"error": True, "message": "Comment text required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        comment.comment = text
        comment.save()

        return Response(
            {
                "error": False,
                "message": "Comment updated",
                "comment": CommentSerializer(comment).data,
            }
        )

    @extend_schema(
        tags=["Invoice Comments"],
        operation_id="comments_destroy",
        responses={200: _MESSAGE},
    )
    def delete(self, request, pk):
        comment, error = self._resolve(request, pk)
        if error:
            return error

        comment.delete()
        return Response(
            {"error": False, "message": "Comment deleted"},
            status=status.HTTP_200_OK,
        )


class InvoiceAttachmentView(APIView):
    """Manage attachments on an invoice"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoice Attachments"],
        operation_id="attachments_create",
        request={
            "multipart/form-data": inline_serializer(
                "InvoiceAttachmentRequest", {"file": serializers.FileField()}
            )
        },
        responses={
            201: _saved("InvoiceAttachmentSaved", "attachment", AttachmentsSerializer())
        },
    )
    def post(self, request, invoice_id):
        invoice, error = get_invoice_or_error(request, invoice_id)
        if error:
            return error

        if not request.FILES.get("file"):
            return Response(
                {"error": True, "message": "File required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        attachment = create_attachment(
            request.FILES.get("file"), invoice, request.profile
        )

        return Response(
            {
                "error": False,
                "message": "Attachment uploaded",
                "attachment": AttachmentsSerializer(attachment).data,
            },
            status=status.HTTP_201_CREATED,
        )


class InvoiceAttachmentDetailView(APIView):
    """Delete an attachment on an invoice.

    Found through its invoice, as the comment view above is: an attachment on
    another module's record, in another org, or on an invoice this caller
    cannot open raises the same 404 as a missing id. It used to be looked up
    org-wide across every module, so an uploader who had lost access to a
    lead could still delete that lead's file through this route, and anyone
    else got a 403 confirming the id existed.
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Invoice Attachments"],
        operation_id="attachments_destroy",
        responses={200: _MESSAGE},
    )
    def delete(self, request, pk):
        attachment = get_on_visible_record_or_404(
            Attachments,
            pk,
            request.profile.org,
            visible_invoices_qs(request.profile),
        )

        # created_by is a User FK, so it must be compared against request.user --
        # comparing it to request.profile is always unequal and locks the
        # uploader out of their own attachment.
        if attachment.created_by_id != request.user.id and not is_org_admin(
            request.profile
        ):
            return Response(
                {"error": True, "message": "Permission denied"},
                status=status.HTTP_403_FORBIDDEN,
            )

        attachment.delete()
        return Response(
            {"error": False, "message": "Attachment deleted"},
            status=status.HTTP_200_OK,
        )

"""The product catalogue."""

from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext, may_configure
from invoices.api_views.schemas import _MESSAGE, _PRODUCT_SAVED, _page
from invoices.models import Product
from invoices.serializer import ProductCreateSerializer, ProductSerializer


class ProductListView(APIView, CappedLimitOffsetPagination):
    """List and create products"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Products"],
        operation_id="products_list",
        responses=_page("ProductPage", ProductSerializer(many=True)),
    )
    def get(self, request):
        queryset = Product.objects.filter(org=request.profile.org)

        # Filter by active status
        if request.query_params.get("is_active"):
            is_active = request.query_params.get("is_active").lower() == "true"
            queryset = queryset.filter(is_active=is_active)

        # Search
        search = request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(sku__icontains=search)
                | Q(description__icontains=search)
            )

        # Category filter
        if request.query_params.get("category"):
            queryset = queryset.filter(category=request.query_params.get("category"))

        # `used_on`: how many distinct invoices each product is a line item on.
        # Annotated once here (the hot path) instead of per row so the list does
        # not fan out into N count queries; `ProductSerializer.get_used_on` reads
        # this attribute and falls back to its own query on the detail views.
        queryset = queryset.annotate(
            used_on_count=Count("invoice_line_items__invoice", distinct=True)
        ).order_by("name")

        results = self.paginate_queryset(queryset, request, view=self)
        return Response(
            {
                "count": self.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": ProductSerializer(results, many=True).data,
            }
        )

    @extend_schema(
        tags=["Products"],
        operation_id="products_create",
        request=ProductCreateSerializer,
        responses={201: _PRODUCT_SAVED},
    )
    def post(self, request):
        # The catalogue is org-wide config: its list prices flow onto every
        # rep's invoices and estimates. Reading it is open to any member (they
        # need it to build line items), but changing it is an admin act, the
        # same posture Organization and Team settings take. A non-admin who
        # curls this endpoint is refused here, not just hidden from in the UI.
        if not may_configure(request.profile):
            return Response(
                {
                    "error": True,
                    "message": "Only an administrator can change the product catalog.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = ProductCreateSerializer(
            data=request.data, context={"request": request}
        )
        if serializer.is_valid():
            product = serializer.save()
            return Response(
                {
                    "error": False,
                    "message": "Product created",
                    "product": ProductSerializer(product).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class ProductDetailView(APIView):
    """Retrieve, update, and delete a product"""

    permission_classes = (IsAuthenticated, HasOrgContext)

    def get_object(self, pk):
        return Product.objects.filter(id=pk, org=self.request.profile.org).first()

    @extend_schema(
        tags=["Products"],
        operation_id="products_retrieve",
        responses=ProductSerializer,
    )
    def get(self, request, pk):
        product = self.get_object(pk)
        if not product:
            return Response(
                {"error": True, "message": "Product not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ProductSerializer(product).data)

    def _require_admin(self, request):
        """Editing the shared catalog is admin-only; see ProductListView.post."""
        if not may_configure(request.profile):
            return Response(
                {
                    "error": True,
                    "message": "Only an administrator can change the product catalog.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return None

    @extend_schema(
        tags=["Products"],
        operation_id="products_update",
        request=ProductCreateSerializer(partial=True),
        responses=_PRODUCT_SAVED,
    )
    def put(self, request, pk):
        product = self.get_object(pk)
        if not product:
            return Response(
                {"error": True, "message": "Product not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        denied = self._require_admin(request)
        if denied:
            return denied

        serializer = ProductCreateSerializer(
            product, data=request.data, partial=True, context={"request": request}
        )
        if serializer.is_valid():
            product = serializer.save()
            return Response(
                {
                    "error": False,
                    "message": "Product updated",
                    "product": ProductSerializer(product).data,
                }
            )

        return Response(
            {"error": True, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @extend_schema(
        tags=["Products"],
        operation_id="products_destroy",
        responses={200: _MESSAGE},
    )
    def delete(self, request, pk):
        product = self.get_object(pk)
        if not product:
            return Response(
                {"error": True, "message": "Product not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        denied = self._require_admin(request)
        if denied:
            return denied

        product.delete()
        return Response(
            {"error": False, "message": "Product deleted"},
            status=status.HTTP_200_OK,
        )

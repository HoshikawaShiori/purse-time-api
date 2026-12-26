from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PublicReadEditorWrite
from apps.catalog.models import Product
from apps.catalog.queries import filter_and_sort_products
from apps.catalog.serializers import ProductSerializer


class ProductListCreateView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        params = dict(request.query_params.items())
        selected_ids_list = (
            request.query_params.getlist('selectedIds[]')
            or request.query_params.getlist('selected_ids[]')
            or request.query_params.getlist('selectedIds')
            or request.query_params.getlist('selected_ids')
        )
        if selected_ids_list:
            params['selected_ids'] = selected_ids_list
        items = filter_and_sort_products(Product.objects.all(), params)
        return Response(ProductSerializer(items, many=True).data)

    def post(self, request):
        serializer = ProductSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        return Response(ProductSerializer(product).data, status=status.HTTP_201_CREATED)


class ProductDetailView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request, pk: str):
        product = get_object_or_404(Product, pk=pk)
        return Response(ProductSerializer(product).data)

    def patch(self, request, pk: str):
        product = Product.objects.filter(pk=pk).first()
        if product is None:
            # Support frontend upsert (`PATCH /products/<new_id>` from ProductEditorPage)
            data = dict(request.data)
            data['id'] = pk
            serializer = ProductSerializer(data=data)
            serializer.is_valid(raise_exception=True)
            created = serializer.save()
            return Response(ProductSerializer(created).data, status=status.HTTP_201_CREATED)

        serializer = ProductSerializer(product, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        return Response(ProductSerializer(updated).data)

    def put(self, request, pk: str):
        return self.patch(request, pk)

    def delete(self, request, pk: str):
        product = get_object_or_404(Product, pk=pk)
        product.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductBySlugView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug: str):
        clean = slug.strip().lower().strip('/')
        product = (
            Product.objects.filter(slug__iexact=clean).first()
            or Product.objects.filter(id__iexact=clean).first()
        )
        if product is None:
            return Response({'detail': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(ProductSerializer(product).data)

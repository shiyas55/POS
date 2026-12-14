from django.urls import path

from .views import (
    BarcodeLookupView,
    CategoryListCreateView,
    ProductDetailView,
    ProductListCreateView,
    ProductSubResourceView,
    UnitConvertView,
    UnitListCreateView,
)

urlpatterns = [
    path("units/", UnitListCreateView.as_view(), name="unit-list-create"),
    path("units/convert/", UnitConvertView.as_view(), name="unit-convert"),
    path("categories/", CategoryListCreateView.as_view(), name="category-list-create"),
    path("products/", ProductListCreateView.as_view(), name="product-list-create"),
    path("products/<uuid:pk>/", ProductDetailView.as_view(), name="product-detail"),
    path("products/<uuid:pk>/<str:resource>/", ProductSubResourceView.as_view(), name="product-subresource"),
    path("barcode-lookup/", BarcodeLookupView.as_view(), name="barcode-lookup"),
]

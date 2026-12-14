from django.urls import path

from .views import (
    BarcodeRuleListCreateView,
    BarcodeScanResolveView,
    LabelTemplateListCreateView,
    PackagedStockListView,
    PluListCreateView,
    RepackListCreateView,
    RepackReverseView,
    WeightLabelGenerateView,
)

urlpatterns = [
    path("rules/", BarcodeRuleListCreateView.as_view(), name="barcode-rule-list-create"),
    path("scan/", BarcodeScanResolveView.as_view(), name="barcode-scan-resolve"),
    path("plu/", PluListCreateView.as_view(), name="plu-list-create"),
    path("packaged/", PackagedStockListView.as_view(), name="packaged-stock-list"),
    path("repacks/", RepackListCreateView.as_view(), name="repack-list-create"),
    path("repacks/<uuid:pk>/reverse/", RepackReverseView.as_view(), name="repack-reverse"),
    path("label-templates/", LabelTemplateListCreateView.as_view(), name="label-template-list-create"),
    path("weight-label/", WeightLabelGenerateView.as_view(), name="weight-label-generate"),
]

from django.urls import path

from .views import (
    MobileInventoryCountView,
    OcrPurchaseListCreateView,
    PurchaseConfirmView,
    PurchaseVoucherListCreateView,
    SmartInventoryReportView,
    SupplierListCreateView,
)

urlpatterns = [
    path("suppliers/", SupplierListCreateView.as_view(), name="supplier-list-create"),
    path("purchases/", PurchaseVoucherListCreateView.as_view(), name="purchase-voucher-list-create"),
    path("smart/", SmartInventoryReportView.as_view(), name="smart-inventory-report"),
    path("ocr-purchases/", OcrPurchaseListCreateView.as_view(), name="ocr-purchase-list-create"),
    path("purchases/<uuid:pk>/confirm/", PurchaseConfirmView.as_view(), name="purchase-confirm"),
    path("mobile-count/", MobileInventoryCountView.as_view(), name="mobile-inventory-count"),
]

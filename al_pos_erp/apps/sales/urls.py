from django.urls import path

from .views import (
    CustomerListCreateView,
    CustomerPaymentView,
    ExpenseListCreateView,
    FinancialReportsView,
    HeldSaleDeleteView,
    HeldSaleListCreateView,
    SaleListCreateView,
    SalesReturnListCreateView,
    SaleVoidView,
    StockMovementListAdjustView,
    UpiQrGenerateView,
    UpiQrVerifyView,
)

urlpatterns = [
    path("sales/", SaleListCreateView.as_view(), name="sale-list-create"),
    path("sales/<uuid:pk>/void/", SaleVoidView.as_view(), name="sale-void"),
    path("returns/", SalesReturnListCreateView.as_view(), name="sales-return-list-create"),
    path("customers/", CustomerListCreateView.as_view(), name="customer-list-create"),
    path("customers/<uuid:pk>/payment/", CustomerPaymentView.as_view(), name="customer-payment"),
    path("expenses/", ExpenseListCreateView.as_view(), name="expense-list-create"),
    path("reports/", FinancialReportsView.as_view(), name="financial-reports"),
    path("upi-qr/", UpiQrGenerateView.as_view(), name="upi-qr-generate"),
    path("upi-qr/<uuid:pk>/verify/", UpiQrVerifyView.as_view(), name="upi-qr-verify"),
    path("held/", HeldSaleListCreateView.as_view(), name="held-sale-list-create"),
    path("held/<uuid:pk>/", HeldSaleDeleteView.as_view(), name="held-sale-delete"),
    path("movements/", StockMovementListAdjustView.as_view(), name="stock-movement-list-adjust"),
]

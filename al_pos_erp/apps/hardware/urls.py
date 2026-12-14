from django.urls import path

from .views import (
    EslGatewayView,
    PairedDeviceListCreateView,
    PairedDeviceVerifyAndPushScanView,
    PrinterListCreateView,
    PrinterTestView,
    PromoSlideView,
    RfidGarmentView,
    ScaleConfigView,
    ScalePluSyncView,
    ScaleReadTestView,
)

urlpatterns = [
    path("scale/", ScaleConfigView.as_view(), name="hardware-scale-config"),
    path("scale/read/", ScaleReadTestView.as_view(), name="hardware-scale-read"),
    path("scale/plu-sync/", ScalePluSyncView.as_view(), name="hardware-scale-plu-sync"),
    path("printers/", PrinterListCreateView.as_view(), name="hardware-printer-list"),
    path("printers/<uuid:pk>/test/", PrinterTestView.as_view(), name="hardware-printer-test"),
    path("pair/", PairedDeviceListCreateView.as_view(), name="hardware-device-pair"),
    path("pair/mobile/", PairedDeviceVerifyAndPushScanView.as_view(), name="hardware-mobile-bridge"),
    path("rfid/", RfidGarmentView.as_view(), name="hardware-rfid-garments"),
    path("esl/", EslGatewayView.as_view(), name="hardware-esl"),
    path("promo-tv/", PromoSlideView.as_view(), name="hardware-promo-tv"),
]

"""URL configuration for AL POS ERP."""

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

urlpatterns = [
    path("api/core/", include("apps.core.urls")),
    path("api/licensing/", include("apps.licensing.urls")),
    path("api/catalog/", include("apps.catalog.urls")),
    path("api/grocery/", include("apps.grocery.urls")),
    path("api/sales/", include("apps.sales.urls")),
    path("api/hardware/", include("apps.hardware.urls")),
    path("api/realtime/", include("apps.realtime.urls")),
    path("api/restaurant/", include("apps.restaurant.urls")),
    path("api/intel/", include("apps.inventory_intel.urls")),
    path("", include("apps.pos_ui.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

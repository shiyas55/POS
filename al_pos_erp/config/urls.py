"""URL configuration for AL POS ERP."""

from django.conf import settings
from django.urls import include, path, re_path
from django.views.static import serve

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
    re_path(
        r"^static/(?P<path>.*)$",
        serve,
        {"document_root": str(settings.BASE_DIR / "apps" / "pos_ui" / "static")},
    ),
    re_path(
        r"^media/(?P<path>.*)$",
        serve,
        {"document_root": str(settings.MEDIA_ROOT)},
    ),
    path("", include("apps.pos_ui.urls")),
]

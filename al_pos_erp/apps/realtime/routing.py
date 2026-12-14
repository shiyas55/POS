from django.urls import re_path

from .consumers import ErpSyncConsumer

websocket_urlpatterns = [
    re_path(r"^ws/sync/(?P<group>[A-Za-z0-9_\-]+)/$", ErpSyncConsumer.as_asgi()),
]

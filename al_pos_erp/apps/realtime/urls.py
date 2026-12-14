from django.urls import path

from .views import RealtimeEventsView

urlpatterns = [
    path("<str:group>/", RealtimeEventsView.as_view(), name="realtime-events"),
]

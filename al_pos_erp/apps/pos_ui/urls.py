from django.urls import path

from .views import display_screen, index, mobile_app

urlpatterns = [
    path("", index, name="pos-ui-index"),
    path("mobile/", mobile_app, name="pos-mobile-app"),
    path("display/<str:screen_type>/", display_screen, name="pos-display-screen"),
]

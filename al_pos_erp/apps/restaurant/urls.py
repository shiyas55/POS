from django.urls import path

from .views import DiningTableListCreateView, KitchenOrderListCreateView, KitchenOrderStatusView

urlpatterns = [
    path("tables/", DiningTableListCreateView.as_view(), name="restaurant-tables"),
    path("orders/", KitchenOrderListCreateView.as_view(), name="restaurant-kot-orders"),
    path("orders/<uuid:pk>/status/", KitchenOrderStatusView.as_view(), name="restaurant-kot-status"),
]

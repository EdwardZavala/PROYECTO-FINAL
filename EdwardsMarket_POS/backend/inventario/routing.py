from django.urls import path

from .consumers import AlertasStockConsumer

websocket_urlpatterns = [
    path("ws/alertas-stock/", AlertasStockConsumer.as_asgi()),
]

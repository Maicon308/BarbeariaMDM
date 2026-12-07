from django.urls import path

from .consumers import AvailabilityConsumer

websocket_urlpatterns = [
    path(
        "ws/shops/<slug:slug>/availability/",
        AvailabilityConsumer.as_asgi(),
        name="shop-availability-websocket",
    ),
]

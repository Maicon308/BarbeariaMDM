from django.urls import path

from .views import BancoInterPixWebhookView, PixChargeCreateView, PixChargeStatusView


urlpatterns = [
    path("webhooks/banco-inter/pix/", BancoInterPixWebhookView.as_view(), name="banco-inter-pix-webhook"),
    path("staff/shops/<slug:slug>/pix-charges/", PixChargeCreateView.as_view(), name="pix-charge-create"),
    path("staff/shops/<slug:slug>/pix-charges/<int:order_id>/", PixChargeStatusView.as_view(), name="pix-charge-status"),
]

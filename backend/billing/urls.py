from django.urls import path

from .views import MercadoPagoWebhookView, PixChargeCreateView, PixChargeStatusView


urlpatterns = [
    path("webhooks/mercadopago/", MercadoPagoWebhookView.as_view(), name="mercadopago-webhook"),
    path("staff/shops/<slug:slug>/pix-charges/", PixChargeCreateView.as_view(), name="pix-charge-create"),
    path("staff/shops/<slug:slug>/pix-charges/<int:order_id>/", PixChargeStatusView.as_view(), name="pix-charge-status"),
]

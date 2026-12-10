from django.contrib import admin

from .models import PixCharge, PixWebhookEvent


@admin.register(PixCharge)
class PixChargeAdmin(admin.ModelAdmin):
    list_display = ["txid", "order", "amount", "status", "expires_at", "paid_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["txid", "order__barbershop__name", "order__barbershop__slug"]
    readonly_fields = ["order", "txid", "amount", "pix_copy_paste", "status", "end_to_end_id", "created_at", "updated_at", "paid_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(PixWebhookEvent)
class PixWebhookEventAdmin(admin.ModelAdmin):
    list_display = ["txid", "end_to_end_id", "received_at"]
    search_fields = ["txid", "end_to_end_id"]
    readonly_fields = ["charge", "txid", "end_to_end_id", "payload_digest", "received_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

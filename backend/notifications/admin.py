from django.contrib import admin

from .models import NotificationOutbox


@admin.register(NotificationOutbox)
class NotificationOutboxAdmin(admin.ModelAdmin):
    list_display = ["created_at", "channel", "template", "recipient", "status", "attempts", "sent_at"]
    list_filter = ["channel", "status", "created_at"]
    search_fields = ["recipient", "idempotency_key"]
    readonly_fields = ["created_at", "sent_at", "attempts", "last_error"]

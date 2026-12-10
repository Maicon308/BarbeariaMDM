from django.contrib import admin

from .models import (
    Appointment,
    AuditLog,
    Barbershop,
    BarberHour,
    BusinessHour,
    Client,
    LicenseKey,
    Membership,
    PlatformBillingSettings,
    Service,
    ShopSubscription,
    SubscriptionOrder,
    SubscriptionPlan,
)

admin.site.site_header = "Barbearia MDM — Administração"
admin.site.site_title = "Barbearia MDM"
admin.site.index_title = "Gestão da plataforma"


class BusinessHourInline(admin.TabularInline):
    model = BusinessHour
    extra = 0


@admin.register(Barbershop)
class BarbershopAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "phone", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [BusinessHourInline]


class BarberHourInline(admin.TabularInline):
    model = BarberHour
    extra = 0


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "barbershop", "role", "is_active"]
    list_filter = ["barbershop", "role", "is_active"]
    inlines = [BarberHourInline]


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ["name", "barbershop", "duration_minutes", "price", "is_active"]
    list_filter = ["barbershop", "is_active"]
    search_fields = ["name"]


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ["starts_at", "barbershop", "client", "service", "barber", "status"]
    list_filter = ["barbershop", "status", "starts_at"]
    search_fields = ["client__name", "client__phone"]
    date_hierarchy = "starts_at"


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ["name", "phone", "barbershop", "created_at"]
    list_filter = ["barbershop"]
    search_fields = ["name", "phone"]
    exclude = ["password_hash"]


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "duration_days", "price", "barber_limit", "is_active"]
    list_editable = ["price", "is_active"]
    ordering = ["display_order"]


@admin.register(ShopSubscription)
class ShopSubscriptionAdmin(admin.ModelAdmin):
    list_display = ["barbershop", "plan", "source", "starts_at", "ends_at"]
    list_filter = ["plan", "source"]


@admin.register(LicenseKey)
class LicenseKeyAdmin(admin.ModelAdmin):
    list_display = ["key_hint", "plan", "assigned_to", "is_active", "created_at", "activated_at"]
    list_filter = ["plan", "is_active"]
    readonly_fields = ["key_digest", "key_hint", "created_at", "activated_at"]
    exclude = ["key_digest"]


@admin.register(SubscriptionOrder)
class SubscriptionOrderAdmin(admin.ModelAdmin):
    list_display = ["barbershop", "plan", "amount", "status", "created_at", "paid_at"]
    list_filter = ["status", "plan"]
    readonly_fields = ["created_at", "paid_at"]


@admin.register(PlatformBillingSettings)
class PlatformBillingSettingsAdmin(admin.ModelAdmin):
    list_display = ["pix_recipient", "pix_city", "updated_at"]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["created_at", "action", "barbershop", "actor", "ip_address"]
    list_filter = ["action", "created_at"]
    search_fields = ["action", "barbershop__name", "actor__username"]
    readonly_fields = ["barbershop", "actor", "action", "ip_address", "details", "created_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

from django.contrib import admin

from .models import (
    Appointment,
    Barbershop,
    BarberHour,
    BusinessHour,
    Client,
    Membership,
    Service,
)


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

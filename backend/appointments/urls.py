from django.urls import path

from .views import (
    AvailabilityView,
    PublicAppointmentCreateView,
    PublicBarbershopView,
    StaffAppointmentListView,
    StaffAppointmentStatusView,
    StaffShopView,
)
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView


urlpatterns = [
    path("auth/token/", TokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("public/shops/<slug:slug>/", PublicBarbershopView.as_view(), name="public-shop"),
    path(
        "public/shops/<slug:slug>/availability/",
        AvailabilityView.as_view(),
        name="public-availability",
    ),
    path(
        "public/shops/<slug:slug>/appointments/",
        PublicAppointmentCreateView.as_view(),
        name="public-appointment-create",
    ),
    path("staff/shops/<slug:slug>/", StaffShopView.as_view(), name="staff-shop"),
    path(
        "staff/shops/<slug:slug>/appointments/",
        StaffAppointmentListView.as_view(),
        name="staff-appointment-list",
    ),
    path(
        "staff/shops/<slug:slug>/appointments/<int:appointment_id>/status/",
        StaffAppointmentStatusView.as_view(),
        name="staff-appointment-status",
    ),
]

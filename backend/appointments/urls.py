from django.urls import path

from .views import (
    AvailabilityView,
    PublicAppointmentCreateView,
    PublicBarbershopView,
    BarberTeamMemberView,
    BarberTeamView,
    ClientLoginView,
    ClientPortalView,
    StaffAppointmentListView,
    StaffAppointmentStatusView,
    StaffShopView,
)
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView


urlpatterns = [
    path("auth/token/", TokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("public/shops/<slug:slug>/", PublicBarbershopView.as_view(), name="public-shop"),
    path("public/shops/<slug:slug>/client/login/", ClientLoginView.as_view(), name="client-login"),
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
    path("staff/shops/<slug:slug>/barbers/", BarberTeamView.as_view(), name="staff-barbers"),
    path(
        "staff/shops/<slug:slug>/barbers/<int:membership_id>/",
        BarberTeamMemberView.as_view(),
        name="staff-barber-detail",
    ),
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
    path("client/shops/<slug:slug>/", ClientPortalView.as_view(), name="client-portal"),
]

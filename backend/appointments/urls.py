from django.urls import path

from .views import (
    AvailabilityView,
    ClientAppointmentCreateView,
    PublicAppointmentCreateView,
    PublicBarbershopView,
    BarberTeamMemberView,
    BarberTeamView,
    ClientLoginView,
    ClientPortalView,
    ClientRatingView,
    StaffAppointmentListView,
    StaffAppointmentStatusView,
    StaffServiceDetailView,
    StaffServiceListView,
    StaffShopView,
)
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from .subscription_views import (
    OwnerLicenseActivationView,
    OwnerSubscriptionView,
    PlatformBillingSettingsView,
    PlatformLicenseKeysView,
    PlatformOrderApproveView,
    PlatformOrderResendView,
    PlatformOrdersView,
    PlatformPlanDetailView,
    PlatformPlansView,
    PublicPlansView,
    PublicShopRegistrationView,
    PublicShopSlugAvailabilityView,
    ShopOnboardingView,
)
from .rental_views import BarberMarketplaceView, BarberRegistrationView, StaffChairRentalView


class ThrottledTokenObtainPairView(TokenObtainPairView):
    throttle_scope = "login"


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_scope = "login"


urlpatterns = [
    path("auth/token/", ThrottledTokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("auth/token/refresh/", ThrottledTokenRefreshView.as_view(), name="token-refresh"),
    path("public/plans/", PublicPlansView.as_view(), name="public-plans"),
    path("public/register-shop/", PublicShopRegistrationView.as_view(), name="public-shop-registration"),
    path("public/register-shop/slug-availability/", PublicShopSlugAvailabilityView.as_view(), name="public-shop-slug-availability"),
    path("public/shops/onboard/", ShopOnboardingView.as_view(), name="shop-onboarding"),
    path("public/barbers/register/", BarberRegistrationView.as_view(), name="barber-registration"),
    path("barber/marketplace/", BarberMarketplaceView.as_view(), name="barber-marketplace"),
    path("barber/marketplace/rentals/", BarberMarketplaceView.as_view(), name="barber-marketplace-rental-request"),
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
    path(
        "client/shops/<slug:slug>/appointments/",
        ClientAppointmentCreateView.as_view(),
        name="client-appointment-create",
    ),
    path("staff/shops/<slug:slug>/", StaffShopView.as_view(), name="staff-shop"),
    path("staff/shops/<slug:slug>/subscription/", OwnerSubscriptionView.as_view(), name="shop-subscription"),
    path("staff/shops/<slug:slug>/subscription/activate/", OwnerLicenseActivationView.as_view(), name="shop-license-activate"),
    path("staff/shops/<slug:slug>/barbers/", BarberTeamView.as_view(), name="staff-barbers"),
    path("staff/shops/<slug:slug>/services/", StaffServiceListView.as_view(), name="staff-services"),
    path("staff/shops/<slug:slug>/services/<int:service_id>/", StaffServiceDetailView.as_view(), name="staff-service-detail"),
    path("staff/shops/<slug:slug>/chair-rentals/", StaffChairRentalView.as_view(), name="staff-chair-rentals"),
    path("staff/shops/<slug:slug>/chair-rentals/<int:request_id>/", StaffChairRentalView.as_view(), name="staff-chair-rental-detail"),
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
    path(
        "client/appointments/<int:appointment_id>/rating/",
        ClientRatingView.as_view(),
        name="client-rating",
    ),
    path("platform/plans/", PlatformPlansView.as_view(), name="platform-plans"),
    path("platform/plans/<int:plan_id>/", PlatformPlanDetailView.as_view(), name="platform-plan-detail"),
    path("platform/billing/", PlatformBillingSettingsView.as_view(), name="platform-billing"),
    path("platform/orders/", PlatformOrdersView.as_view(), name="platform-orders"),
    path("platform/orders/<int:order_id>/approve/", PlatformOrderApproveView.as_view(), name="platform-order-approve"),
    path("platform/orders/<int:order_id>/resend/", PlatformOrderResendView.as_view(), name="platform-order-resend"),
    path("platform/license-keys/", PlatformLicenseKeysView.as_view(), name="platform-license-keys"),
]

from datetime import time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from billing.providers.mercadopago import MercadoPagoApiError

from .models import (
    Appointment,
    Barbershop,
    BarberHour,
    BusinessHour,
    Client,
    Membership,
    PlatformBillingSettings,
    Service,
    ShopSubscription,
    SubscriptionOrder,
    SubscriptionPlan,
)


class PublicBookingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.shop = Barbershop.objects.create(
            name="Barbearia Central",
            slug="central",
            timezone="America/Sao_Paulo",
        )
        plan = SubscriptionPlan.objects.get(code=SubscriptionPlan.Code.TRIAL_7)
        now = timezone.now()
        ShopSubscription.objects.create(
            barbershop=self.shop,
            plan=plan,
            source=ShopSubscription.Source.TRIAL,
            starts_at=now,
            ends_at=now + timedelta(days=7),
        )
        for weekday in range(7):
            BusinessHour.objects.create(
                barbershop=self.shop,
                weekday=weekday,
                opens_at=time(0, 0),
                closes_at=time(23, 59),
            )
        user = get_user_model().objects.create_user(
            username="barbeiro",
            first_name="João",
            password="not-used-in-test",
        )
        self.barber = Membership.objects.create(
            barbershop=self.shop,
            user=user,
            role=Membership.Role.BARBER,
        )
        for weekday in range(7):
            BarberHour.objects.create(
                membership=self.barber,
                weekday=weekday,
                starts_at=time(0, 0),
                ends_at=time(23, 59),
            )
        self.service = Service.objects.create(
            barbershop=self.shop,
            name="Corte",
            duration_minutes=30,
            price=Decimal("40.00"),
        )
        self.starts_at = timezone.now() + timedelta(days=1)
        self.starts_at = self.starts_at.replace(
            hour=15, minute=0, second=0, microsecond=0
        )

    def test_booking_creates_client_and_appointment(self):
        response = self.client.post(
            reverse("public-appointment-create", args=[self.shop.slug]),
            {
                "service_id": self.service.pk,
                "starts_at": self.starts_at.isoformat(),
                "customer_name": "Maria Silva",
                "phone": "(11) 99999-9999",
                "customer_password": "cliente-password-82",
            },
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Appointment.objects.count(), 1)
        appointment = Appointment.objects.get()
        self.assertEqual(appointment.barbershop, self.shop)
        self.assertEqual(appointment.barber, self.barber)
        self.assertEqual(appointment.ends_at - appointment.starts_at, timedelta(minutes=30))

    def test_booking_rejects_overlapping_appointment(self):
        Appointment.objects.create(
            barbershop=self.shop,
            client=Client.objects.create(
                barbershop=self.shop, name="Cliente existente", phone="11988888888"
            ),
            service=self.service,
            barber=self.barber,
            starts_at=self.starts_at,
            ends_at=self.starts_at + timedelta(minutes=30),
        )

        response = self.client.post(
            reverse("public-appointment-create", args=[self.shop.slug]),
            {
                "service_id": self.service.pk,
                "starts_at": self.starts_at.isoformat(),
                "customer_name": "Outra pessoa",
                "phone": "11977777777",
                "customer_password": "cliente-password-82",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_booking_rejects_service_from_another_shop(self):
        other_shop = Barbershop.objects.create(name="Outra", slug="outra")
        other_service = Service.objects.create(
            barbershop=other_shop,
            name="Serviço privado",
            duration_minutes=20,
            price=Decimal("10.00"),
        )

        response = self.client.post(
            reverse("public-appointment-create", args=[self.shop.slug]),
            {
                "service_id": other_service.pk,
                "starts_at": self.starts_at.isoformat(),
                "customer_name": "Joana",
                "phone": "11966666666",
                "customer_password": "cliente-password-82",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 0)


class ShopRegistrationAndTenantTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.trial = SubscriptionPlan.objects.get(code=SubscriptionPlan.Code.TRIAL_7)

    def test_self_service_registration_sanitizes_and_resolves_slug_collision(self):
        Barbershop.objects.create(name="Existing", slug="barbearia-central")
        response = self.client.post(
            reverse("public-shop-registration"),
            {
                "name": "Barbearia Central",
                "slug": "Barbearia Central",
                "owner_name": "Maria Silva",
                "email": "maria@example.com",
                "username": "maria-central",
                "phone": "11999998888",
                "password": "Complex-Random-Passphrase-82!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        shop = Barbershop.objects.get(slug=response.data["shop_slug"])
        self.assertEqual(shop.slug, "barbearia-central-2")
        self.assertEqual(shop.memberships.get().role, Membership.Role.OWNER)
        subscription = ShopSubscription.objects.get(barbershop=shop)
        self.assertEqual(subscription.plan, self.trial)
        self.assertAlmostEqual(
            (subscription.ends_at - subscription.starts_at).total_seconds(),
            7 * 24 * 60 * 60,
            delta=2,
        )

    def test_slug_availability_returns_a_collision_free_suggestion(self):
        Barbershop.objects.create(name="Central", slug="barbearia-central")
        response = self.client.get(
            reverse("public-shop-slug-availability"), {"slug": "Barbearia Central"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["available"])
        self.assertEqual(response.data["suggested_slug"], "barbearia-central-2")

    @patch("billing.services.charge_payload", return_value={"qr_code_data_url": "data:image/svg+xml;base64,test"})
    @patch("billing.services.create_pix_charge")
    @patch("billing.providers.mercadopago.is_configured", return_value=True)
    def test_paid_onboarding_returns_automatic_mercadopago_pix_charge(
        self, _mercadopago_configured, create_charge, _charge_payload
    ):
        create_charge.return_value = SimpleNamespace(pix_copy_paste="000201pix")

        response = self.client.post(
            reverse("shop-onboarding"),
            {
                "name": "Barbearia para Teste Pix",
                "slug": "teste-pix-onboarding",
                "owner_name": "Ana Silva",
                "email": "ana@example.com",
                "username": "ana-teste-pix",
                "password": "Complex-Random-Passphrase-82!",
                "phone": "11999998888",
                "plan_code": SubscriptionPlan.Code.PRO,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["pix"]["pix_copia_e_cola"], "000201pix")
        self.assertEqual(response.data["pix"]["qr_code_data_url"], "data:image/svg+xml;base64,test")
        self.assertEqual(response.data["order"]["status"], SubscriptionOrder.Status.PENDING)
        create_charge.assert_called_once()
        self.assertEqual(create_charge.call_args.args[1], "ana@example.com")

    @patch("billing.providers.mercadopago.is_configured", return_value=False)
    def test_paid_onboarding_keeps_manual_pix_when_mercado_pago_token_is_missing(self, _mp_configured):
        PlatformBillingSettings.objects.create(
            pix_key="chave-manual@example.com",
            pix_recipient="Barbearia MDM",
            pix_city="Sao Paulo",
        )

        response = self.client.post(
            reverse("shop-onboarding"),
            {
                "name": "Barbearia Pix Manual",
                "slug": "teste-pix-manual",
                "owner_name": "Ana Silva",
                "email": "ana-manual@example.com",
                "username": "ana-manual-pix",
                "password": "Complex-Random-Passphrase-82!",
                "phone": "11999998888",
                "plan_code": SubscriptionPlan.Code.PRO,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["pix"]["pix_key"], "chave-manual@example.com")
        self.assertEqual(response.data["order"]["status"], SubscriptionOrder.Status.PENDING)
        self.assertNotIn("pix_copia_e_cola", response.data["pix"])

    @patch("billing.providers.mercadopago.is_configured", return_value=True)
    @patch(
        "billing.services.create_pix_charge",
        side_effect=MercadoPagoApiError("Mercado Pago HTTP 401: invalid token"),
    )
    def test_onboarding_keeps_manual_checkout_available_when_provider_fails(self, create_charge, _mp_configured):
        PlatformBillingSettings.objects.create(pix_key="manual@example.com")

        response = self.client.post(
            reverse("shop-onboarding"),
            {
                "name": "Barbearia Pix Alternativo",
                "slug": "teste-pix-alternativo",
                "owner_name": "Ana Silva",
                "email": "ana-alternativo@example.com",
                "username": "ana-alternativo",
                "password": "Complex-Random-Passphrase-82!",
                "phone": "11999998888",
                "plan_code": SubscriptionPlan.Code.PRO,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["pix"]["pix_key"], "manual@example.com")
        self.assertIn("HTTP 401", response.data["message"])
        create_charge.assert_called_once()

    def test_owner_from_shop_a_cannot_read_shop_b_staff_endpoint(self):
        shop_a = Barbershop.objects.create(name="A", slug="shop-a")
        shop_b = Barbershop.objects.create(name="B", slug="shop-b")
        plan = SubscriptionPlan.objects.get(code=SubscriptionPlan.Code.TRIAL_7)
        now = timezone.now()
        for shop in (shop_a, shop_b):
            ShopSubscription.objects.create(
                barbershop=shop,
                plan=plan,
                source=ShopSubscription.Source.TRIAL,
                starts_at=now,
                ends_at=now + timedelta(days=7),
            )
        owner = get_user_model().objects.create_user(username="shop_a_owner", password="unused")
        Membership.objects.create(barbershop=shop_a, user=owner, role=Membership.Role.OWNER)
        barber_user = get_user_model().objects.create_user(username="shop_b_barber", password="unused")
        barber = Membership.objects.create(barbershop=shop_b, user=barber_user, role=Membership.Role.BARBER)
        service = Service.objects.create(
            barbershop=shop_b,
            name="Corte reservado",
            duration_minutes=30,
            price=Decimal("40.00"),
        )
        appointment = Appointment.objects.create(
            barbershop=shop_b,
            client=Client.objects.create(barbershop=shop_b, name="Cliente B", phone="11911112222"),
            service=service,
            barber=barber,
            starts_at=now + timedelta(days=1),
            ends_at=now + timedelta(days=1, minutes=30),
        )
        self.client.force_authenticate(user=owner)

        response = self.client.get(reverse("staff-shop", args=[shop_b.slug]))

        self.assertEqual(response.status_code, 404)
        response = self.client.patch(
            reverse("staff-appointment-status", args=[shop_b.slug, appointment.pk]),
            {"status": Appointment.Status.CANCELLED},
            format="json",
        )
        appointment.refresh_from_db()
        self.assertEqual(response.status_code, 404)
        self.assertEqual(appointment.status, Appointment.Status.BOOKED)

    def test_expired_subscription_blocks_staff_data(self):
        shop = Barbershop.objects.create(name="Expired", slug="expired-shop")
        plan = SubscriptionPlan.objects.get(code=SubscriptionPlan.Code.TRIAL_7)
        now = timezone.now()
        ShopSubscription.objects.create(
            barbershop=shop,
            plan=plan,
            source=ShopSubscription.Source.TRIAL,
            starts_at=now - timedelta(days=8),
            ends_at=now - timedelta(days=1),
        )
        owner = get_user_model().objects.create_user(username="expired_owner", password="unused")
        Membership.objects.create(barbershop=shop, user=owner, role=Membership.Role.OWNER)
        self.client.force_authenticate(user=owner)

        response = self.client.get(reverse("staff-shop", args=[shop.slug]))

        self.assertEqual(response.status_code, 402)


class RemainingPublicBookingTests(TestCase):
    def setUp(self):
        PublicBookingTests.setUp(self)

    def test_availability_returns_future_slots_for_requested_service(self):
        requested_date = (timezone.localdate() + timedelta(days=1)).isoformat()

        response = self.client.get(
            reverse("public-availability", args=[self.shop.slug]),
            {"service_id": self.service.pk, "date": requested_date},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["slots"])
        self.assertTrue(
            all(slot["barber_id"] == self.barber.pk for slot in response.data["slots"])
        )

    def test_availability_rejects_non_numeric_service_id(self):
        response = self.client.get(
            reverse("public-availability", args=[self.shop.slug]),
            {"service_id": "invalid", "date": timezone.localdate().isoformat()},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("service_id", response.data)

    def test_booking_rejects_invalid_cpf(self):
        response = self.client.post(
            reverse("public-appointment-create", args=[self.shop.slug]),
            {
                "service_id": self.service.pk,
                "starts_at": self.starts_at.isoformat(),
                "customer_name": "Ana Silva",
                "phone": "(11) 99999-9999",
                "cpf": "111.111.111-11",
                "customer_password": "cliente-password-82",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 0)

    def test_booking_rejects_time_outside_available_slot_grid(self):
        unaligned_start = self.starts_at.replace(minute=7)

        response = self.client.post(
            reverse("public-appointment-create", args=[self.shop.slug]),
            {
                "service_id": self.service.pk,
                "starts_at": unaligned_start.isoformat(),
                "customer_name": "Ana Silva",
                "phone": "(11) 99999-9999",
                "customer_password": "cliente-password-82",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 0)

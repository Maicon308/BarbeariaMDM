from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    Appointment,
    Barbershop,
    BarberHour,
    BusinessHour,
    Client,
    Membership,
    Service,
)


class PublicBookingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.shop = Barbershop.objects.create(
            name="Barbearia Central",
            slug="central",
            timezone="America/Sao_Paulo",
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
            },
        )

        self.assertEqual(response.status_code, 201)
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
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 0)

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
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 0)

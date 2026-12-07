from datetime import time

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from appointments.models import (
    Barbershop,
    BarberHour,
    BusinessHour,
    Membership,
    Service,
)


class Command(BaseCommand):
    help = "Cria dados fictícios para testar o fluxo de agendamento local."

    def handle(self, *args, **options):
        user_model = get_user_model()
        shop, _ = Barbershop.objects.get_or_create(
            slug="barbearia-demo",
            defaults={
                "name": "Barbearia Demo",
                "phone": "(11) 99999-9999",
                "address": "Rua Exemplo, 100 — São Paulo",
            },
        )
        for weekday in range(6):
            BusinessHour.objects.update_or_create(
                barbershop=shop,
                weekday=weekday,
                defaults={
                    "opens_at": time(9, 0),
                    "closes_at": time(19, 0),
                    "is_closed": False,
                },
            )
        user, _ = user_model.objects.get_or_create(
            username="barbeiro.demo",
            defaults={
                "first_name": "Rafael",
                "last_name": "Barbeiro",
                "is_active": True,
            },
        )
        membership, _ = Membership.objects.update_or_create(
            barbershop=shop,
            user=user,
            defaults={"role": Membership.Role.BARBER, "is_active": True},
        )
        for weekday in range(6):
            BarberHour.objects.update_or_create(
                membership=membership,
                weekday=weekday,
                defaults={
                    "starts_at": time(9, 0),
                    "ends_at": time(19, 0),
                    "is_off": False,
                },
            )
        Service.objects.get_or_create(
            barbershop=shop,
            name="Corte masculino",
            defaults={
                "description": "Corte clássico ou degradê",
                "duration_minutes": 45,
                "price": "45.00",
            },
        )
        Service.objects.get_or_create(
            barbershop=shop,
            name="Barba",
            defaults={
                "description": "Acabamento com toalha quente",
                "duration_minutes": 30,
                "price": "30.00",
            },
        )
        self.stdout.write(self.style.SUCCESS("Dados de demonstração criados."))

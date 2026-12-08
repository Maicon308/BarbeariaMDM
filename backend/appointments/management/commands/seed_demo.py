from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.utils import timezone

from appointments.models import (
    Appointment,
    Barbershop,
    BarberHour,
    BusinessHour,
    Client,
    LoyaltyStamp,
    PlatformBillingSettings,
    Membership,
    Service,
    ShopSubscription,
    SubscriptionPlan,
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
        plans = {}
        for code, name, days, trial, active, order in (
            (SubscriptionPlan.Code.TRIAL_7, "Teste grátis · 7 dias", 7, True, True, 0),
            (SubscriptionPlan.Code.MONTHS_6, "Plano semestral · 6 meses", 183, False, False, 1),
            (SubscriptionPlan.Code.YEAR_1, "Plano anual · 1 ano", 365, False, False, 2),
            (SubscriptionPlan.Code.YEARS_3, "Plano trienal · 3 anos", 1095, False, False, 3),
        ):
            plan, _ = SubscriptionPlan.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "duration_days": days,
                    "price": "0.00",
                    "is_trial": trial,
                    "is_active": active,
                    "display_order": order,
                },
            )
            plans[code] = plan
        PlatformBillingSettings.objects.get_or_create(pk=1)
        ShopSubscription.objects.get_or_create(
            barbershop=shop,
            defaults={
                "plan": plans[SubscriptionPlan.Code.YEARS_3],
                "source": ShopSubscription.Source.LICENSE,
                "starts_at": timezone.now(),
                "ends_at": timezone.now() + timedelta(days=1095),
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
        if not user.has_usable_password():
            user.set_password("BarbeiroDemo123!")
            user.save(update_fields=["password"])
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
        corte, _ = Service.objects.get_or_create(
            barbershop=shop,
            name="Corte masculino",
            defaults={
                "description": "Corte clássico ou degradê",
                "duration_minutes": 45,
                "price": "45.00",
            },
        )
        if not corte.is_featured:
            corte.is_featured = True
            corte.save(update_fields=["is_featured"])
        Service.objects.get_or_create(
            barbershop=shop,
            name="Barba",
            defaults={
                "description": "Acabamento com toalha quente",
                "duration_minutes": 30,
                "price": "30.00",
            },
        )
        admin_user, created = user_model.objects.get_or_create(
            username="admin.demo",
            defaults={"first_name": "Maicon", "last_name": "Administrador", "is_active": True},
        )
        if created or not admin_user.has_usable_password():
            admin_user.set_password("AdminDemo123!")
            admin_user.save(update_fields=["password"])
        Membership.objects.update_or_create(
            barbershop=shop,
            user=admin_user,
            defaults={"role": Membership.Role.OWNER, "is_active": True},
        )

        customer, created = Client.objects.get_or_create(
            barbershop=shop,
            phone="11999990001",
            defaults={"name": "Lucas Almeida", "loyalty_stamps": 9},
        )
        if created or not customer.password_hash:
            customer.password_hash = make_password("ClienteDemo123!")
            customer.loyalty_stamps = 9
            customer.save(update_fields=["password_hash", "loyalty_stamps"])
        if not LoyaltyStamp.objects.filter(client=customer).exists():
            stamp_day = timezone.localdate() - timedelta(days=14)
            while stamp_day.weekday() == 6:
                stamp_day -= timedelta(days=1)
            for stamp_number in range(1, 10):
                stamp_start = timezone.make_aware(
                    datetime.combine(stamp_day, time(13, 0)),
                    timezone.get_current_timezone(),
                )
                stamped_appointment, _ = Appointment.objects.get_or_create(
                    barbershop=shop,
                    client=customer,
                    starts_at=stamp_start,
                    defaults={
                        "service": corte,
                        "barber": membership,
                        "ends_at": stamp_start + timedelta(minutes=corte.duration_minutes),
                        "price_at_booking": corte.price,
                        "status": Appointment.Status.COMPLETED,
                        "payment_method": Appointment.PaymentMethod.PIX,
                        "payment_status": Appointment.PaymentStatus.PAID,
                        "amount_received": corte.price,
                        "completed_at": stamp_start + timedelta(minutes=corte.duration_minutes),
                        "paid_at": stamp_start + timedelta(minutes=corte.duration_minutes),
                        "rating": 5 if stamp_number == 9 else None,
                        "review": "Atendimento impecável e corte no estilo que eu queria." if stamp_number == 9 else "",
                    },
                )
                LoyaltyStamp.objects.get_or_create(
                    client=customer,
                    appointment=stamped_appointment,
                    defaults={
                        "cycle_number": 1,
                        "stamp_number": stamp_number,
                        "earned_at": stamped_appointment.completed_at,
                    },
                )
                stamp_day += timedelta(days=1)
                while stamp_day.weekday() == 6:
                    stamp_day += timedelta(days=1)
        second_customer, _ = Client.objects.get_or_create(
            barbershop=shop,
            phone="11999990002",
            defaults={"name": "Bruno Costa", "loyalty_stamps": 3},
        )

        next_day = timezone.localdate() + timedelta(days=1)
        while next_day.weekday() == 6:
            next_day += timedelta(days=1)
        tomorrow_start = timezone.make_aware(
            datetime.combine(next_day, time(15, 0)),
            timezone.get_current_timezone(),
        )
        for client, start, state in (
            (customer, tomorrow_start, Appointment.Status.CONFIRMED),
            (second_customer, tomorrow_start + timedelta(hours=1), Appointment.Status.BOOKED),
        ):
            Appointment.objects.get_or_create(
                barbershop=shop,
                client=client,
                starts_at=start,
                defaults={
                    "service": corte,
                    "barber": membership,
                    "ends_at": start + timedelta(minutes=corte.duration_minutes),
                    "price_at_booking": corte.price,
                    "status": state,
                },
            )

        service_day = timezone.localdate()
        if service_day.weekday() == 6:
            service_day -= timedelta(days=1)
        completed_start = timezone.make_aware(
            datetime.combine(service_day, time(11, 0)),
            timezone.get_current_timezone(),
        )
        if completed_start >= timezone.now():
            previous_day = service_day - timedelta(days=1)
            while previous_day.weekday() == 6:
                previous_day -= timedelta(days=1)
            completed_start = timezone.make_aware(
                datetime.combine(previous_day, time(15, 0)),
                timezone.get_current_timezone(),
            )
        completed, created = Appointment.objects.get_or_create(
            barbershop=shop,
            client=second_customer,
            starts_at=completed_start,
            defaults={
                "service": corte,
                "barber": membership,
                "ends_at": completed_start + timedelta(minutes=corte.duration_minutes),
                "price_at_booking": corte.price,
                "status": Appointment.Status.COMPLETED,
                "payment_method": Appointment.PaymentMethod.CASH,
                "payment_status": Appointment.PaymentStatus.PAID,
                "amount_received": "50.00",
                "change_due": "5.00",
                "completed_at": completed_start + timedelta(minutes=corte.duration_minutes),
                "paid_at": completed_start + timedelta(minutes=corte.duration_minutes),
            },
        )
        if created:
            self.stdout.write("Acesso admin: admin.demo / AdminDemo123!")
            self.stdout.write("Acesso barbeiro: barbeiro.demo / BarbeiroDemo123!")
            self.stdout.write("Acesso cliente: (11) 99999-0001 / ClienteDemo123!")
        self.stdout.write(self.style.SUCCESS("Dados de demonstração criados."))

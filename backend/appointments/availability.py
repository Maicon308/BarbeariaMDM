from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone

from .models import Appointment, BarberHour, BusinessHour, Membership


SLOT_INTERVAL_MINUTES = 15


def get_available_slots(barbershop, service, requested_date):
    timezone_for_shop = ZoneInfo(barbershop.timezone)
    weekday = requested_date.weekday()
    shop_hours = BusinessHour.objects.filter(
        barbershop=barbershop, weekday=weekday, is_closed=False
    ).first()
    if shop_hours is None:
        return []

    barber_hours = BarberHour.objects.filter(
        membership__barbershop=barbershop,
        membership__role=Membership.Role.BARBER,
        membership__is_active=True,
        membership__user__is_active=True,
        weekday=weekday,
        is_off=False,
        starts_at__lt=shop_hours.closes_at,
        ends_at__gt=shop_hours.opens_at,
    ).filter(
        (Q(membership__expires_at__isnull=True) | Q(membership__expires_at__gt=timezone.now()))
        & (Q(membership__starts_at__isnull=True) | Q(membership__starts_at__lte=timezone.now()))
    ).select_related("membership", "membership__user")

    day_start = datetime.combine(requested_date, time.min, tzinfo=timezone_for_shop)
    day_end = day_start + timedelta(days=1)
    booked_appointments = Appointment.objects.filter(
        barbershop=barbershop,
        starts_at__lt=day_end,
        ends_at__gt=day_start,
    ).exclude(status=Appointment.Status.CANCELLED)

    slots = []
    for barber_hour in barber_hours:
        open_at = max(shop_hours.opens_at, barber_hour.starts_at)
        close_at = min(shop_hours.closes_at, barber_hour.ends_at)
        candidate = datetime.combine(requested_date, open_at, tzinfo=timezone_for_shop)
        finish_boundary = datetime.combine(
            requested_date, close_at, tzinfo=timezone_for_shop
        )

        while candidate + timedelta(minutes=service.duration_minutes) <= finish_boundary:
            ends_at = candidate + timedelta(minutes=service.duration_minutes)
            has_conflict = booked_appointments.filter(
                barber=barber_hour.membership,
                starts_at__lt=ends_at,
                ends_at__gt=candidate,
            ).exists()
            if candidate > timezone.now() and not has_conflict:
                slots.append(
                    {
                        "starts_at": candidate.isoformat(),
                        "barber_id": barber_hour.membership_id,
                        "barber_name": (
                            barber_hour.membership.user.get_full_name()
                            or barber_hour.membership.user.username
                        ),
                    }
                )
            candidate += timedelta(minutes=SLOT_INTERVAL_MINUTES)

    return sorted(slots, key=lambda slot: (slot["starts_at"], slot["barber_name"]))

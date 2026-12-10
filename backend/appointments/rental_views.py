import calendar
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    BarberHour,
    Barbershop,
    BusinessHour,
    ChairRentalOffer,
    ChairRentalRequest,
    Membership,
)
from .subscription_access import shop_subscription_is_active
from .views import get_staff_membership


PERIOD_PRICE_FIELD = {
    ChairRentalRequest.Period.DAY: "day_price",
    ChairRentalRequest.Period.WEEK: "week_price",
    ChairRentalRequest.Period.MONTH: "month_price",
    ChairRentalRequest.Period.YEAR: "year_price",
}


def rental_end_date(starts_on, period, units):
    months = units if period == ChairRentalRequest.Period.MONTH else units * 12
    if period == ChairRentalRequest.Period.DAY:
        return starts_on + timedelta(days=units - 1)
    if period == ChairRentalRequest.Period.WEEK:
        return starts_on + timedelta(days=(units * 7) - 1)
    month_index = (starts_on.year * 12) + starts_on.month - 1 + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    day = min(starts_on.day, calendar.monthrange(year, month)[1])
    return date(year, month, day) - timedelta(days=1)


def chair_offer_payload(offer, reserved=None):
    return {
        "id": offer.pk,
        "shop_name": offer.barbershop.name,
        "slug": offer.barbershop.slug,
        "address": offer.barbershop.address,
        "phone": offer.barbershop.phone,
        "seats_available": offer.seats_available,
        "reserved_now": reserved,
        "prices": {
            "day": str(offer.day_price),
            "week": str(offer.week_price),
            "month": str(offer.month_price),
            "year": str(offer.year_price),
        },
        "notes": offer.notes,
        "is_active": offer.is_active,
    }


def rental_request_payload(request):
    return {
        "id": request.pk,
        "shop_name": request.barbershop.name,
        "slug": request.barbershop.slug,
        "barber": request.barber.get_full_name() or request.barber.username,
        "period": request.period,
        "period_display": request.get_period_display(),
        "units": request.units,
        "starts_on": request.starts_on,
        "ends_on": request.ends_on,
        "amount": str(request.amount),
        "status": request.status,
        "status_display": request.get_status_display(),
        "created_at": request.created_at,
    }


class BarberRegistrationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "shop_registration"

    def post(self, request):
        name = str(request.data.get("name", "")).strip()
        username = str(request.data.get("username", "")).strip()
        email = str(request.data.get("email", "")).strip().lower()
        password = str(request.data.get("password", ""))
        user_model = get_user_model()
        if len(name) < 2 or len(username) < 3 or len(password) < 8:
            raise ValidationError({"detail": "Informe nome, usuario e senha com pelo menos 8 caracteres."})
        if user_model.objects.filter(username=username).exists():
            raise ValidationError({"username": "Esse usuario ja esta em uso."})
        try:
            password_validation.validate_password(password)
        except DjangoValidationError as error:
            raise ValidationError({"password": list(error.messages)}) from error
        name_parts = name.split(maxsplit=1)
        user = user_model.objects.create_user(
            username=username,
            email=email,
            first_name=name_parts[0],
            last_name=name_parts[1] if len(name_parts) > 1 else "",
            password=password,
        )
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "name": user.get_full_name() or user.username,
            },
            status=status.HTTP_201_CREATED,
        )


class BarberMarketplaceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        offers = ChairRentalOffer.objects.filter(
            is_active=True,
            seats_available__gt=0,
            barbershop__is_active=True,
            barbershop__subscription__ends_at__gt=timezone.now(),
        ).select_related("barbershop")
        today = timezone.localdate()
        offer_data = []
        for offer in offers:
            reserved = ChairRentalRequest.objects.filter(
                barbershop=offer.barbershop,
                status=ChairRentalRequest.Status.APPROVED,
                starts_on__lte=today,
                ends_on__gte=today,
            ).count()
            offer_data.append(chair_offer_payload(offer, max(0, offer.seats_available - reserved)))
        requests = ChairRentalRequest.objects.filter(barber=request.user).select_related("barbershop", "barber")
        memberships = Membership.objects.filter(
            user=request.user,
            role=Membership.Role.BARBER,
            is_active=True,
        ).filter(
            (Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
            & (Q(starts_at__isnull=True) | Q(starts_at__lte=timezone.now()))
        ).select_related("barbershop")
        return Response(
            {
                "name": request.user.get_full_name() or request.user.username,
                "offers": offer_data,
                "requests": [rental_request_payload(item) for item in requests],
                "shops": [
                    {"name": item.barbershop.name, "slug": item.barbershop.slug, "expires_at": item.expires_at}
                    for item in memberships
                ],
            }
        )

    def post(self, request):
        offer_id = request.data.get("offer_id")
        period = str(request.data.get("period", ""))
        try:
            units = int(request.data.get("units", 1))
            starts_on = date.fromisoformat(str(request.data.get("starts_on", "")))
        except (TypeError, ValueError) as error:
            raise ValidationError({"starts_on": "Informe a data inicial e a duracao do aluguel."}) from error
        if period not in PERIOD_PRICE_FIELD:
            raise ValidationError({"period": "Escolha dia, semana, mes ou ano."})
        if not 1 <= units <= 365:
            raise ValidationError({"units": "A duracao deve ficar entre 1 e 365 periodos."})
        if starts_on < timezone.localdate():
            raise ValidationError({"starts_on": "A data inicial nao pode estar no passado."})
        with transaction.atomic():
            offer = get_object_or_404(
                ChairRentalOffer.objects.select_for_update().select_related("barbershop"),
                pk=offer_id,
                is_active=True,
                seats_available__gt=0,
                barbershop__is_active=True,
            )
            if not shop_subscription_is_active(offer.barbershop):
                raise ValidationError({"detail": "Esta barbearia esta com os alugueis pausados."})
            if Membership.objects.filter(
                user=request.user,
                barbershop=offer.barbershop,
                is_active=True,
            ).filter(
                (Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
                & (Q(starts_at__isnull=True) | Q(starts_at__lte=timezone.now()))
            ).exists():
                raise ValidationError({"detail": "Voce ja faz parte da equipe desta barbearia."})
            price = getattr(offer, PERIOD_PRICE_FIELD[period])
            if price <= 0:
                raise ValidationError({"period": "Este periodo ainda nao tem um preco disponivel."})
            ends_on = rental_end_date(starts_on, period, units)
            reserved = ChairRentalRequest.objects.filter(
                barbershop=offer.barbershop,
                status=ChairRentalRequest.Status.APPROVED,
                starts_on__lte=ends_on,
                ends_on__gte=starts_on,
            ).count()
            if reserved >= offer.seats_available:
                raise ValidationError({"detail": "Nao ha cadeira disponivel para todo esse periodo."})
            rental = ChairRentalRequest.objects.create(
                barbershop=offer.barbershop,
                barber=request.user,
                period=period,
                units=units,
                starts_on=starts_on,
                ends_on=ends_on,
                amount=price * units,
            )
        return Response(rental_request_payload(rental), status=status.HTTP_201_CREATED)


class StaffChairRentalView(APIView):
    permission_classes = [IsAuthenticated]

    def get_manager(self, request, slug):
        membership = get_staff_membership(request.user, slug)
        if membership.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
            raise PermissionDenied("Somente o dono pode gerenciar vagas para aluguel.")
        return membership

    def get(self, request, slug):
        manager = self.get_manager(request, slug)
        offer, _ = ChairRentalOffer.objects.get_or_create(barbershop=manager.barbershop)
        rentals = ChairRentalRequest.objects.filter(barbershop=manager.barbershop).select_related("barber")
        return Response(
            {
                "offer": chair_offer_payload(offer),
                "requests": [rental_request_payload(item) for item in rentals],
            }
        )

    def put(self, request, slug):
        manager = self.get_manager(request, slug)
        try:
            seats = int(request.data.get("seats_available", 0))
            prices = {
                field: Decimal(str(request.data.get(field, "0")))
                for field in ("day_price", "week_price", "month_price", "year_price")
            }
        except (TypeError, ValueError, InvalidOperation) as error:
            raise ValidationError({"detail": "Informe vagas e valores validos."}) from error
        if not 0 <= seats <= 999:
            raise ValidationError({"seats_available": "Informe entre 0 e 999 cadeiras."})
        if any(price < 0 or price > Decimal("999999.99") for price in prices.values()):
            raise ValidationError({"detail": "Os valores devem ficar entre R$ 0,00 e R$ 999.999,99."})
        offer, _ = ChairRentalOffer.objects.get_or_create(barbershop=manager.barbershop)
        offer.seats_available = seats
        for field, value in prices.items():
            setattr(offer, field, value)
        offer.notes = str(request.data.get("notes", "")).strip()[:500]
        offer.is_active = bool(request.data.get("is_active", False)) and seats > 0
        if offer.is_active and not any(price > 0 for price in prices.values()):
            raise ValidationError({"detail": "Defina pelo menos um valor de aluguel antes de publicar a vaga."})
        offer.save()
        return Response(chair_offer_payload(offer))

    def patch(self, request, slug, request_id=None):
        manager = self.get_manager(request, slug)
        action = str(request.data.get("action", ""))
        if action not in {ChairRentalRequest.Status.APPROVED, ChairRentalRequest.Status.REJECTED}:
            raise ValidationError({"action": "Escolha aprovar ou recusar."})
        with transaction.atomic():
            rental = get_object_or_404(
                ChairRentalRequest.objects.select_for_update().select_related("barber", "barbershop"),
                pk=request_id,
                barbershop=manager.barbershop,
                status=ChairRentalRequest.Status.PENDING,
            )
            if action == ChairRentalRequest.Status.APPROVED:
                offer = get_object_or_404(
                    ChairRentalOffer.objects.select_for_update(),
                    barbershop=manager.barbershop,
                    is_active=True,
                )
                overlapping = ChairRentalRequest.objects.filter(
                    barbershop=manager.barbershop,
                    status=ChairRentalRequest.Status.APPROVED,
                    starts_on__lte=rental.ends_on,
                    ends_on__gte=rental.starts_on,
                ).count()
                if overlapping >= offer.seats_available:
                    raise ValidationError({"detail": "As cadeiras estao ocupadas nesse periodo."})
                zone = ZoneInfo(manager.barbershop.timezone)
                starts_at = timezone.make_aware(
                    datetime.combine(rental.starts_on, time.min), zone
                )
                expires_at = timezone.make_aware(
                    datetime.combine(rental.ends_on + timedelta(days=1), time.min), zone
                )
                membership = Membership.objects.filter(
                    barbershop=manager.barbershop, user=rental.barber
                ).first()
                if membership and membership.role != Membership.Role.BARBER:
                    raise ValidationError({"detail": "Este usuario ja tem outro perfil nesta barbearia."})
                barber_limit = manager.barbershop.subscription.plan.barber_limit
                if barber_limit is not None:
                    overlapping_memberships = Membership.objects.filter(
                        barbershop=manager.barbershop,
                        role=Membership.Role.BARBER,
                        is_active=True,
                        user__is_active=True,
                    ).filter(
                        (Q(starts_at__isnull=True) | Q(starts_at__lt=expires_at))
                        & (Q(expires_at__isnull=True) | Q(expires_at__gt=starts_at))
                    )
                    active_during_rental = overlapping_memberships.count()
                    membership_already_counted = bool(
                        membership and overlapping_memberships.filter(pk=membership.pk).exists()
                    )
                    if not membership_already_counted:
                        active_during_rental += 1
                    if active_during_rental > barber_limit:
                        raise ValidationError({"detail": f"O plano atual permite até {barber_limit} barbeiro(s) nesse período."})
                if membership is None:
                    membership = Membership.objects.create(
                        barbershop=manager.barbershop,
                        user=rental.barber,
                        role=Membership.Role.BARBER,
                        is_active=True,
                        starts_at=starts_at,
                        expires_at=expires_at,
                    )
                    for business_hour in BusinessHour.objects.filter(barbershop=manager.barbershop):
                        opens_at, closes_at = business_hour.opens_at, business_hour.closes_at
                        if business_hour.is_closed:
                            opens_at = opens_at.replace(hour=9, minute=0)
                            closes_at = opens_at.replace(hour=9, minute=1)
                        BarberHour.objects.update_or_create(
                            membership=membership,
                            weekday=business_hour.weekday,
                            defaults={
                                "starts_at": opens_at,
                                "ends_at": closes_at,
                                "is_off": business_hour.is_closed,
                            },
                        )
                else:
                    membership.is_active = True
                    if membership.expires_at and membership.expires_at <= timezone.now():
                        membership.starts_at = starts_at
                        membership.expires_at = expires_at
                    elif membership.expires_at and expires_at > membership.expires_at:
                        membership.expires_at = expires_at
                    membership.save(update_fields=["is_active", "starts_at", "expires_at"])
                rental.status = ChairRentalRequest.Status.APPROVED
            else:
                rental.status = ChairRentalRequest.Status.REJECTED
            rental.decided_at = timezone.now()
            rental.decided_by = request.user
            rental.save(update_fields=["status", "decided_at", "decided_by"])
        return Response(rental_request_payload(rental))

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django_filters.rest_framework import DjangoFilterBackend
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import AccessToken

from .availability import get_available_slots
from .audit import record_audit
from .client_auth import ClientTokenAuthentication
from .filters import AppointmentFilter
from .models import (
    Appointment, Barbershop, BarberHour, BusinessHour, Client, CustomerAccount, LoyaltyStamp,
    Membership, Service,
)
from .serializers import PublicAppointmentSerializer, PublicBarbershopSerializer
from .realtime import publish_availability_change
from .subscription_access import require_shop_subscription
from .staff_serializers import (
    BarberCreateSerializer,
    BarberUpdateSerializer,
    StaffAppointmentSerializer,
    StaffAppointmentStatusSerializer,
)


def get_staff_membership(user, slug):
    membership = get_object_or_404(
        Membership.objects.select_related("barbershop", "user").filter(
            (Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
            & (Q(starts_at__isnull=True) | Q(starts_at__lte=timezone.now()))
        ),
        user=user,
        barbershop__slug=slug,
        barbershop__is_active=True,
        is_active=True,
    )
    require_shop_subscription(membership.barbershop)
    return membership


class PublicBarbershopView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        require_shop_subscription(barbershop)
        cache_key = f"public-shop:v1:{barbershop.slug}"
        payload = cache.get(cache_key)
        if payload is None:
            payload = PublicBarbershopSerializer(barbershop).data
            cache.set(cache_key, payload, timeout=60)
        return Response(payload)


class AvailabilityView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        require_shop_subscription(barbershop)
        date_value = request.query_params.get("date")
        service_id = request.query_params.get("service_id")
        if not date_value or not service_id:
            raise ValidationError(
                {"detail": "Informe date (AAAA-MM-DD) e service_id."}
            )

        try:
            requested_date = date.fromisoformat(date_value)
        except ValueError as error:
            raise ValidationError({"date": "Data inválida; use AAAA-MM-DD."}) from error

        try:
            service_id = int(service_id)
        except ValueError as error:
            raise ValidationError({"service_id": "Identificador de serviço inválido."}) from error
        if service_id < 1:
            raise ValidationError({"service_id": "Identificador de serviço inválido."})

        service = barbershop.services.filter(pk=service_id, is_active=True).first()
        if service is None:
            raise ValidationError({"service_id": "Serviço indisponível."})

        slots = get_available_slots(barbershop, service, requested_date)
        return Response({"date": date_value, "slots": slots})


class PublicAppointmentCreateView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public_booking"

    def post(self, request, slug, trusted_client=None):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        require_shop_subscription(barbershop)
        booking_payload = request.data.copy()
        if trusted_client:
            if isinstance(trusted_client, Client) and trusted_client.barbershop_id != barbershop.pk:
                raise PermissionDenied("Esta conta nao pertence a esta barbearia.")
            booking_payload.update({
                "customer_name": trusted_client.name,
                "phone": trusted_client.phone,
                "cpf": trusted_client.cpf,
                "customer_password": "",
            })
        serializer = PublicAppointmentSerializer(
            data=booking_payload,
            context={
                "barbershop": barbershop,
                "authenticated_client": trusted_client if isinstance(trusted_client, Client) else None,
                "authenticated_customer": trusted_client if isinstance(trusted_client, CustomerAccount) else None,
            },
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        service = data["service"]

        try:
            with transaction.atomic():
                # Serializes public bookings for this shop so overlapping requests
                # cannot both claim the same barber and time.
                Barbershop.objects.select_for_update().get(pk=barbershop.pk)

                starts_at = data["starts_at"]
                ends_at = starts_at + timedelta(minutes=service.duration_minutes)
                shop_timezone = ZoneInfo(barbershop.timezone)
                shop_local_start = starts_at.astimezone(shop_timezone)

                if starts_at <= timezone.now():
                    raise ValidationError(
                        {"starts_at": "Escolha um horário futuro."}
                    )

                requested_barber_id = data.get("barber_id")
                available_slots = get_available_slots(
                    barbershop, service, shop_local_start.date()
                )
                matching_slot = next(
                    (
                        slot
                        for slot in available_slots
                        if datetime.fromisoformat(slot["starts_at"]) == starts_at
                        and (
                            requested_barber_id is None
                            or slot["barber_id"] == requested_barber_id
                        )
                    ),
                    None,
                )
                if matching_slot is None:
                    raise ValidationError(
                        {
                            "starts_at": (
                                "Este horário não está mais disponível. "
                                "Escolha outro horário."
                            )
                        }
                    )
                chosen_barber = Membership.objects.select_related("user").get(
                    pk=matching_slot["barber_id"],
                    barbershop=barbershop,
                    role=Membership.Role.BARBER,
                    is_active=True,
                    user__is_active=True,
                )

                if isinstance(trusted_client, Client):
                    client = trusted_client
                elif isinstance(trusted_client, CustomerAccount):
                    client = Client.objects.filter(
                        barbershop=barbershop, phone=trusted_client.phone
                    ).first()
                    if client is None:
                        client = Client.objects.create(
                            barbershop=barbershop,
                            account=trusted_client,
                            name=trusted_client.name,
                            phone=trusted_client.phone,
                            cpf=trusted_client.cpf,
                        )
                    else:
                        client.account = trusted_client
                        client.name = trusted_client.name
                        client.cpf = trusted_client.cpf
                        client.save(update_fields=["account", "name", "cpf"])
                else:
                    password = data.get("customer_password", "")
                    account, account_created = CustomerAccount.objects.get_or_create(
                        phone=data["phone"],
                        defaults={
                            "name": data["customer_name"],
                            "cpf": data.get("cpf", ""),
                            "password_hash": make_password(password) if password else "",
                        },
                    )
                    if not account_created:
                        account.name = data["customer_name"]
                        if data.get("cpf"):
                            account.cpf = data["cpf"]
                        update_fields = ["name", "cpf"]
                        if password and not account.password_hash:
                            account.password_hash = make_password(password)
                            update_fields.append("password_hash")
                        account.save(update_fields=update_fields)
                    client, created = Client.objects.get_or_create(
                        barbershop=barbershop,
                        phone=data["phone"],
                        defaults={
                            "name": data["customer_name"],
                            "cpf": data.get("cpf", ""),
                            "account": account,
                        },
                    )
                    if not created:
                        client.name = data["customer_name"]
                        if data.get("cpf"):
                            client.cpf = data["cpf"]
                        client.account = account
                        update_fields = ["name", "cpf", "account"]
                        if password and not client.password_hash:
                            client.password_hash = make_password(password)
                            update_fields.append("password_hash")
                        client.save(update_fields=update_fields)
                    elif password:
                        client.password_hash = make_password(password)
                        client.save(update_fields=["password_hash"])

                appointment = Appointment.objects.create(
                    barbershop=barbershop,
                    client=client,
                    service=service,
                    barber=chosen_barber,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    price_at_booking=service.price,
                )
                record_audit(
                    "appointment.created",
                    request=request,
                    barbershop=barbershop,
                    details={"appointment_id": appointment.pk, "service_id": service.pk, "barber_id": chosen_barber.pk},
                )
                from notifications.services import enqueue_notification

                enqueue_notification(
                    channel="whatsapp",
                    recipient=client.phone,
                    template="appointment_confirmation",
                    payload={"appointment": timezone.localtime(starts_at, shop_timezone).strftime("%d/%m/%Y às %H:%M"), "service": service.name},
                    idempotency_key=f"appointment-confirmation:{appointment.pk}",
                    barbershop=barbershop,
                )
                transaction.on_commit(
                    lambda: publish_availability_change(
                        barbershop.slug, shop_local_start.date().isoformat()
                    )
                )
        except IntegrityError as error:
            raise ValidationError(
                {"detail": "Não foi possível concluir a reserva. Tente outro horário."}
            ) from error

        return Response(
            {
                "id": appointment.pk,
                "status": appointment.status,
                "starts_at": appointment.starts_at,
                "ends_at": appointment.ends_at,
                "service": service.name,
                "barber": chosen_barber.user.get_full_name()
                or chosen_barber.user.username,
            },
            status=status.HTTP_201_CREATED,
        )


class ClientAppointmentCreateView(PublicAppointmentCreateView):
    authentication_classes = [ClientTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, slug):
        return super().post(request, slug, trusted_client=request.user)


class StaffShopView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        membership = get_staff_membership(request.user, slug)
        ratings = Appointment.objects.filter(
            barbershop=membership.barbershop, rating__isnull=False
        )
        if membership.role == Membership.Role.BARBER:
            ratings = ratings.filter(barber=membership)
        rating_summary = ratings.aggregate(average=Avg("rating"), count=Count("rating"))
        return Response(
            {
                "id": membership.barbershop_id,
                "name": membership.barbershop.name,
                "slug": membership.barbershop.slug,
                "timezone": membership.barbershop.timezone,
                "role": membership.role,
                "role_display": membership.get_role_display(),
                "user_name": request.user.get_full_name() or request.user.get_username(),
                "rating_average": round(rating_summary["average"], 1)
                if rating_summary["average"] else None,
                "rating_count": rating_summary["count"],
                "is_platform_admin": request.user.is_superuser,
            }
        )


class StaffAppointmentListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = StaffAppointmentSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = AppointmentFilter
    search_fields = [
        "client__name",
        "client__phone",
        "service__name",
        "barber__user__first_name",
        "barber__user__last_name",
    ]
    ordering_fields = ["starts_at", "status", "created_at"]
    ordering = ["starts_at"]

    def get_queryset(self):
        membership = get_staff_membership(self.request.user, self.kwargs["slug"])
        allowed_roles = {
            Membership.Role.OWNER,
            Membership.Role.ADMIN,
            Membership.Role.BARBER,
            Membership.Role.RECEPTION,
        }
        if membership.role not in allowed_roles:
            raise PermissionDenied("Seu perfil não pode acessar a agenda.")
        self.request.barbershop = membership.barbershop
        appointments = Appointment.objects.filter(
            barbershop=membership.barbershop
        ).select_related("client", "service", "barber__user")
        if membership.role == Membership.Role.BARBER:
            appointments = appointments.filter(barber=membership)
        return appointments


class StaffAppointmentStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, slug, appointment_id):
        membership = get_staff_membership(request.user, slug)
        appointments = Appointment.objects.filter(barbershop=membership.barbershop)
        if membership.role == Membership.Role.BARBER:
            appointments = appointments.filter(barber=membership)
        elif membership.role not in {
            Membership.Role.OWNER,
            Membership.Role.ADMIN,
            Membership.Role.RECEPTION,
        }:
            raise PermissionDenied("Seu perfil não pode alterar atendimentos.")

        with transaction.atomic():
            appointment = get_object_or_404(
                appointments.select_for_update().select_related("client", "service", "barber__user"),
                pk=appointment_id,
            )
            serializer = StaffAppointmentStatusSerializer(
                appointment, data=request.data, partial=True
            )
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            previous_status = appointment.status
            next_status = data.get("status", appointment.status)

            if next_status == Appointment.Status.COMPLETED:
                client = Client.objects.select_for_update().get(pk=appointment.client_id)
                payment_method = data["payment_method"]
                price = appointment.price_at_booking
                if price is None:
                    price = appointment.service.price

                if payment_method == Appointment.PaymentMethod.LOYALTY:
                    if client.loyalty_rewards < 1:
                        raise ValidationError(
                            {"payment_method": "Este cliente ainda não tem um corte grátis disponível."}
                        )
                    client.loyalty_rewards -= 1
                    amount_received = Decimal("0.00")
                    change_due = Decimal("0.00")
                    appointment.loyalty_redeemed = True
                elif payment_method == Appointment.PaymentMethod.CASH:
                    amount_received = data.get("amount_received")
                    if amount_received is None:
                        raise ValidationError(
                            {"amount_received": "Informe quanto o cliente entregou em dinheiro."}
                        )
                    if amount_received < price:
                        raise ValidationError(
                            {"amount_received": "O valor recebido não cobre o serviço."}
                        )
                    change_due = amount_received - price
                else:
                    amount_received = price
                    change_due = Decimal("0.00")

                if payment_method != Appointment.PaymentMethod.LOYALTY:
                    client.loyalty_stamps += 1
                    if client.loyalty_stamps >= 10:
                        client.loyalty_stamps -= 10
                        client.loyalty_rewards += 1
                client.save(update_fields=["loyalty_stamps", "loyalty_rewards"])

                appointment.status = next_status
                appointment.payment_method = payment_method
                appointment.payment_status = Appointment.PaymentStatus.PAID
                appointment.amount_received = amount_received
                appointment.change_due = change_due
                appointment.completed_at = timezone.now()
                appointment.paid_at = timezone.now()
                appointment.save(
                    update_fields=[
                        "status",
                        "payment_method",
                        "payment_status",
                        "amount_received",
                        "change_due",
                        "loyalty_redeemed",
                        "completed_at",
                        "paid_at",
                    ]
                )
                if payment_method != Appointment.PaymentMethod.LOYALTY:
                    last_stamp = LoyaltyStamp.objects.filter(client=client).order_by(
                        "-cycle_number", "-stamp_number"
                    ).first()
                    if last_stamp is None:
                        cycle_number = 1
                        stamp_number = 10 if client.loyalty_rewards else max(1, client.loyalty_stamps)
                    elif last_stamp.stamp_number >= 10:
                        cycle_number = last_stamp.cycle_number + 1
                        stamp_number = 1
                    else:
                        cycle_number = last_stamp.cycle_number
                        stamp_number = last_stamp.stamp_number + 1
                    LoyaltyStamp.objects.create(
                        client=client,
                        appointment=appointment,
                        cycle_number=cycle_number,
                        stamp_number=stamp_number,
                        earned_at=appointment.completed_at,
                    )
            else:
                appointment.status = next_status
                appointment.save(update_fields=["status"])

            if next_status != previous_status:
                record_audit(
                    "appointment.status_changed",
                    request=request,
                    barbershop=membership.barbershop,
                    details={"appointment_id": appointment.pk, "from": previous_status, "to": next_status},
                )

            service_date = appointment.starts_at.astimezone(
                ZoneInfo(membership.barbershop.timezone)
            ).date().isoformat()
            transaction.on_commit(
                lambda: publish_availability_change(
                    membership.barbershop.slug, service_date
                )
            )
        return Response(StaffAppointmentSerializer(appointment).data)


class BarberTeamView(APIView):
    permission_classes = [IsAuthenticated]

    def get_membership(self, request, slug):
        membership = get_staff_membership(request.user, slug)
        if membership.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
            raise PermissionDenied("Somente o administrador pode gerenciar a equipe.")
        return membership

    def get(self, request, slug):
        manager = self.get_membership(request, slug)
        members = Membership.objects.filter(
            barbershop=manager.barbershop, role=Membership.Role.BARBER
        ).select_related("user")
        stats = {
            row["barber_id"]: row
            for row in Appointment.objects.filter(barbershop=manager.barbershop)
            .values("barber_id")
            .annotate(
                appointment_count=Count("id"),
                rating_average=Avg("rating"),
                rating_count=Count("rating"),
            )
        }
        now = timezone.now()
        return Response(
            {
                "barber_limit": manager.barbershop.subscription.plan.barber_limit,
                "members": [
                    {
                        "id": member.pk,
                        "name": member.user.get_full_name() or member.user.username,
                        "username": member.user.username,
                        "is_active": (
                            member.is_active
                            and member.user.is_active
                            and (member.starts_at is None or member.starts_at <= now)
                            and (member.expires_at is None or member.expires_at > now)
                        ),
                        "appointment_count": stats.get(member.pk, {}).get("appointment_count", 0),
                        "rating_average": stats.get(member.pk, {}).get("rating_average"),
                        "rating_count": stats.get(member.pk, {}).get("rating_count", 0),
                    }
                    for member in members
                ],
            }
        )

    def post(self, request, slug):
        manager = self.get_membership(request, slug)
        serializer = BarberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name_parts = serializer.validated_data["name"].split(maxsplit=1)
        try:
            with transaction.atomic():
                barber_limit = manager.barbershop.subscription.plan.barber_limit
                now = timezone.now()
                active_barbers = Membership.objects.filter(
                    barbershop=manager.barbershop,
                    role=Membership.Role.BARBER,
                    is_active=True,
                    user__is_active=True,
                ).filter(
                    (Q(expires_at__isnull=True) | Q(expires_at__gt=now))
                    & (Q(starts_at__isnull=True) | Q(starts_at__lte=now))
                ).count()
                if barber_limit is not None and active_barbers >= barber_limit:
                    raise ValidationError({"detail": f"O plano atual permite até {barber_limit} barbeiro(s)."})
                user = get_user_model().objects.create_user(
                    username=serializer.validated_data["username"],
                    first_name=name_parts[0],
                    last_name=name_parts[1] if len(name_parts) > 1 else "",
                    password=serializer.validated_data["password"],
                )
                member = Membership.objects.create(
                    barbershop=manager.barbershop,
                    user=user,
                    role=Membership.Role.BARBER,
                )
                for business_hour in BusinessHour.objects.filter(
                    barbershop=manager.barbershop
                ):
                    opens_at = business_hour.opens_at
                    closes_at = business_hour.closes_at
                    if business_hour.is_closed:
                        opens_at = opens_at.replace(hour=9, minute=0)
                        closes_at = opens_at.replace(hour=9, minute=1)
                    BarberHour.objects.create(
                        membership=member,
                        weekday=business_hour.weekday,
                        starts_at=opens_at,
                        ends_at=closes_at,
                        is_off=business_hour.is_closed,
                    )
                record_audit(
                    "barber.created",
                    request=request,
                    barbershop=manager.barbershop,
                    details={"membership_id": member.pk, "username": user.username},
                )
        except IntegrityError as error:
            raise ValidationError({"username": "Não foi possível criar esse usuário."}) from error
        return Response(
            {
                "id": member.pk,
                "name": user.get_full_name() or user.username,
                "username": user.username,
                "is_active": True,
                "appointment_count": 0,
                "rating_average": None,
                "rating_count": 0,
            },
            status=status.HTTP_201_CREATED,
        )


class BarberTeamMemberView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, slug, membership_id):
        manager = get_staff_membership(request.user, slug)
        if manager.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
            raise PermissionDenied("Somente o administrador pode gerenciar a equipe.")
        member = get_object_or_404(
            Membership.objects.select_related("user"),
            pk=membership_id,
            barbershop=manager.barbershop,
            role=Membership.Role.BARBER,
        )
        serializer = BarberUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "is_active" in data:
            if data["is_active"] and not member.is_active and member.user.is_active:
                barber_limit = manager.barbershop.subscription.plan.barber_limit
                now = timezone.now()
                active_barbers = Membership.objects.filter(
                    barbershop=manager.barbershop,
                    role=Membership.Role.BARBER,
                    is_active=True,
                    user__is_active=True,
                ).exclude(pk=member.pk).filter(
                    (Q(expires_at__isnull=True) | Q(expires_at__gt=now))
                    & (Q(starts_at__isnull=True) | Q(starts_at__lte=now))
                ).count()
                if barber_limit is not None and active_barbers >= barber_limit:
                    raise ValidationError({"detail": f"O plano atual permite até {barber_limit} barbeiro(s)."})
            member.is_active = data["is_active"]
            member.save(update_fields=["is_active"])
        if "password" in data:
            member.user.set_password(data["password"])
            member.user.save(update_fields=["password"])
        if "is_active" in data:
            record_audit(
                "barber.activation_changed" if member.is_active else "barber.deactivated",
                request=request,
                barbershop=manager.barbershop,
                details={"membership_id": member.pk, "is_active": member.is_active},
            )
        return Response(
            {
                "id": member.pk,
                "name": member.user.get_full_name() or member.user.username,
                "username": member.user.username,
                "is_active": member.is_active and member.user.is_active,
            }
        )


class StaffServiceListView(APIView):
    permission_classes = [IsAuthenticated]

    def get_manager(self, request, slug):
        member = get_staff_membership(request.user, slug)
        if member.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
            raise PermissionDenied("Somente o dono pode alterar serviços e preços.")
        return member

    def get(self, request, slug):
        manager = self.get_manager(request, slug)
        return Response(
            [
                {
                    "id": service.pk,
                    "name": service.name,
                    "description": service.description,
                    "duration_minutes": service.duration_minutes,
                    "price": str(service.price),
                    "is_featured": service.is_featured,
                }
                for service in Service.objects.filter(barbershop=manager.barbershop)
            ]
        )


class StaffServiceDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, slug, service_id):
        manager = get_staff_membership(request.user, slug)
        if manager.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
            raise PermissionDenied("Somente o dono pode alterar serviços e preços.")
        service = get_object_or_404(
            Service, pk=service_id, barbershop=manager.barbershop
        )
        previous_price = service.price
        if "price" in request.data:
            try:
                price = Decimal(str(request.data["price"]))
            except Exception as error:
                raise ValidationError({"price": "Informe um preço válido."}) from error
            if price < 0 or price > Decimal("999999.99"):
                raise ValidationError({"price": "O preço deve ficar entre R$ 0,00 e R$ 999.999,99."})
            service.price = price
        if "is_featured" in request.data:
            featured = bool(request.data["is_featured"])
            with transaction.atomic():
                if featured:
                    Service.objects.filter(barbershop=manager.barbershop).exclude(
                        pk=service.pk
                    ).update(is_featured=False)
                service.is_featured = featured
                service.save()
        else:
            service.save()
        if service.price != previous_price:
            record_audit(
                "service.price_changed",
                request=request,
                barbershop=manager.barbershop,
                details={"service_id": service.pk, "from": str(previous_price), "to": str(service.price)},
            )
        return Response(
            {
                "id": service.pk,
                "name": service.name,
                "description": service.description,
                "duration_minutes": service.duration_minutes,
                "price": str(service.price),
                "is_featured": service.is_featured,
            }
        )


class ClientLoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "login"

    def post(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        phone = "".join(character for character in str(request.data.get("phone", "")) if character.isdigit())
        password = str(request.data.get("password", ""))
        account = CustomerAccount.objects.filter(phone=phone).first()
        if account and account.password_hash and check_password(password, account.password_hash):
            token = AccessToken()
            token["customer_id"] = account.pk
            return Response({"access": str(token), "name": account.name, "shop_name": barbershop.name})

        # Accept legacy shop-scoped accounts during migration or when a phone
        # number was already registered with different passwords in old shops.
        client = Client.objects.select_related("account").filter(
            barbershop=barbershop, phone=phone
        ).first()
        if not client or not client.password_hash or not check_password(password, client.password_hash):
            raise AuthenticationFailed("Telefone ou senha invalidos.")
        token = AccessToken()
        token["client_id"] = client.pk
        token["shop_id"] = barbershop.pk
        return Response({"access": str(token), "name": client.name, "shop_name": barbershop.name})


class ClientPortalView(APIView):
    authentication_classes = [ClientTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        principal = request.user
        if isinstance(principal, CustomerAccount):
            account = principal
            client = Client.objects.filter(barbershop=barbershop, account=account).first()
            if client is None:
                client = Client.objects.filter(barbershop=barbershop, phone=account.phone).first()
                if client:
                    client.account = account
                    client.save(update_fields=["account"])
            appointments = Appointment.objects.filter(client__account=account)
            customer_name = account.name
            customer_phone = account.phone
        else:
            client = principal
            account = client.account
            appointments = (
                Appointment.objects.filter(client__account=account)
                if account else Appointment.objects.filter(client=client)
            )
            customer_name = account.name if account else client.name
            customer_phone = account.phone if account else client.phone

        appointment_list = list(
            appointments.select_related("barbershop", "service", "barber__user")
            .order_by("-starts_at")
        )
        local_client = client
        last_stamp = (
            LoyaltyStamp.objects.filter(client=local_client)
            .order_by("-cycle_number", "-stamp_number")
            .first()
            if local_client else None
        )
        cycle_number = last_stamp.cycle_number if last_stamp else 1
        card_stamps = (
            LoyaltyStamp.objects.filter(client=local_client, cycle_number=cycle_number)
            .select_related("appointment__service", "appointment__barber__user")
            if local_client else LoyaltyStamp.objects.none()
        )
        completed = [appointment for appointment in appointment_list if appointment.status == Appointment.Status.COMPLETED]
        total_spent = sum(
            (
                max(
                    Decimal("0.00"),
                    (appointment.amount_received or Decimal("0.00")) - appointment.change_due,
                )
                for appointment in completed
                if appointment.payment_status == Appointment.PaymentStatus.PAID
            ),
            Decimal("0.00"),
        )
        available_shops = Barbershop.objects.filter(
            is_active=True, subscription__ends_at__gt=timezone.now()
        ).values("name", "slug", "address")

        return Response(
            {
                "name": customer_name,
                "phone": customer_phone,
                "shop_name": barbershop.name,
                "loyalty_stamps": local_client.loyalty_stamps if local_client else 0,
                "loyalty_rewards": local_client.loyalty_rewards if local_client else 0,
                "loyalty_cycle": cycle_number,
                "total_cuts": len(completed),
                "total_spent": str(total_spent),
                "shops": list(available_shops),
                "loyalty_card": [
                    {
                        "number": stamp.stamp_number,
                        "date": stamp.earned_at,
                        "service": stamp.appointment.service.name,
                        "barber": stamp.appointment.barber.user.get_full_name()
                        or stamp.appointment.barber.user.username,
                    }
                    for stamp in card_stamps
                ],
                "appointments": [
                    {
                        "id": appointment.pk,
                        "starts_at": appointment.starts_at,
                        "ends_at": appointment.ends_at,
                        "status": appointment.status,
                        "service": appointment.service.name,
                        "barber": appointment.barber.user.get_full_name()
                        or appointment.barber.user.username,
                        "price": appointment.price_at_booking or appointment.service.price,
                        "payment_method": appointment.get_payment_method_display(),
                        "payment_status": appointment.get_payment_status_display(),
                        "change_due": appointment.change_due,
                        "loyalty_redeemed": appointment.loyalty_redeemed,
                        "rating": appointment.rating,
                        "review": appointment.review,
                        "shop_name": appointment.barbershop.name,
                        "shop_slug": appointment.barbershop.slug,
                    }
                    for appointment in appointment_list
                ],
            }
        )


class ClientRatingView(APIView):
    authentication_classes = [ClientTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, appointment_id):
        appointments = Appointment.objects.select_related("client")
        if isinstance(request.user, CustomerAccount):
            appointments = appointments.filter(client__account=request.user)
        else:
            appointments = appointments.filter(client=request.user)
        appointment = get_object_or_404(appointments, pk=appointment_id)
        if appointment.status != Appointment.Status.COMPLETED:
            raise ValidationError({"detail": "Avalie depois que o atendimento for concluído."})
        try:
            rating = int(request.data.get("rating"))
        except (TypeError, ValueError) as error:
            raise ValidationError({"rating": "Escolha uma nota de 1 a 5."}) from error
        if not 1 <= rating <= 5:
            raise ValidationError({"rating": "Escolha uma nota de 1 a 5."})
        review = str(request.data.get("review", "")).strip()
        if len(review) > 500:
            raise ValidationError({"review": "A avaliação deve ter até 500 caracteres."})
        appointment.rating = rating
        appointment.review = review
        appointment.save(update_fields=["rating", "review"])
        return Response({"rating": appointment.rating, "review": appointment.review})

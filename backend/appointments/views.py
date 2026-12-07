from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django_filters.rest_framework import DjangoFilterBackend
from django.db import IntegrityError, transaction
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
from .client_auth import ClientTokenAuthentication
from .filters import AppointmentFilter
from .models import Appointment, Barbershop, BarberHour, BusinessHour, Client, Membership
from .serializers import PublicAppointmentSerializer, PublicBarbershopSerializer
from .realtime import publish_availability_change
from .staff_serializers import (
    BarberCreateSerializer,
    BarberUpdateSerializer,
    StaffAppointmentSerializer,
    StaffAppointmentStatusSerializer,
)


def get_staff_membership(user, slug):
    return get_object_or_404(
        Membership.objects.select_related("barbershop", "user"),
        user=user,
        barbershop__slug=slug,
        barbershop__is_active=True,
        is_active=True,
    )


class PublicBarbershopView(APIView):
    def get(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        return Response(PublicBarbershopSerializer(barbershop).data)


class AvailabilityView(APIView):
    def get(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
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
    def post(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        serializer = PublicAppointmentSerializer(
            data=request.data, context={"barbershop": barbershop}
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

                client, created = Client.objects.get_or_create(
                    barbershop=barbershop,
                    phone=data["phone"],
                    defaults={
                        "name": data["customer_name"],
                        "cpf": data.get("cpf", ""),
                    },
                )
                password = data.get("customer_password", "")
                if not created:
                    client.name = data["customer_name"]
                    if data.get("cpf"):
                        client.cpf = data["cpf"]
                    update_fields = ["name", "cpf"]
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


class StaffShopView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        membership = get_staff_membership(request.user, slug)
        return Response(
            {
                "id": membership.barbershop_id,
                "name": membership.barbershop.name,
                "slug": membership.barbershop.slug,
                "timezone": membership.barbershop.timezone,
                "role": membership.role,
                "role_display": membership.get_role_display(),
                "user_name": request.user.get_full_name() or request.user.get_username(),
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
            else:
                appointment.status = next_status
                appointment.save(update_fields=["status"])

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
        return Response(
            [
                {
                    "id": member.pk,
                    "name": member.user.get_full_name() or member.user.username,
                    "username": member.user.username,
                    "is_active": member.is_active and member.user.is_active,
                    "appointment_count": member.appointments.count(),
                }
                for member in members
            ]
        )

    def post(self, request, slug):
        manager = self.get_membership(request, slug)
        serializer = BarberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name_parts = serializer.validated_data["name"].split(maxsplit=1)
        try:
            with transaction.atomic():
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
        except IntegrityError as error:
            raise ValidationError({"username": "Não foi possível criar esse usuário."}) from error
        return Response(
            {
                "id": member.pk,
                "name": user.get_full_name() or user.username,
                "username": user.username,
                "is_active": True,
                "appointment_count": 0,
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
            member.is_active = data["is_active"]
            member.save(update_fields=["is_active"])
        if "password" in data:
            member.user.set_password(data["password"])
            member.user.save(update_fields=["password"])
        return Response(
            {
                "id": member.pk,
                "name": member.user.get_full_name() or member.user.username,
                "username": member.user.username,
                "is_active": member.is_active and member.user.is_active,
            }
        )


class ClientLoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        phone = "".join(character for character in str(request.data.get("phone", "")) if character.isdigit())
        password = str(request.data.get("password", ""))
        client = Client.objects.filter(barbershop=barbershop, phone=phone).first()
        if not client or not client.password_hash or not check_password(
            password, client.password_hash
        ):
            raise AuthenticationFailed("Telefone ou senha inválidos.")
        token = AccessToken()
        token["client_id"] = client.pk
        token["shop_id"] = barbershop.pk
        return Response({"access": str(token), "name": client.name})


class ClientPortalView(APIView):
    authentication_classes = [ClientTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        barbershop = get_object_or_404(Barbershop, slug=slug, is_active=True)
        client = request.user
        if client.barbershop_id != barbershop.pk:
            raise PermissionDenied("Esta conta não pertence a esta barbearia.")
        appointments = (
            Appointment.objects.filter(barbershop=barbershop, client=client)
            .select_related("service", "barber__user")
            .order_by("-starts_at")
        )
        return Response(
            {
                "name": client.name,
                "phone": client.phone,
                "loyalty_stamps": client.loyalty_stamps,
                "loyalty_rewards": client.loyalty_rewards,
                "appointments": [
                    {
                        "id": appointment.pk,
                        "starts_at": appointment.starts_at,
                        "ends_at": appointment.ends_at,
                        "status": appointment.status,
                        "service": appointment.service.name,
                        "barber": appointment.barber.user.get_full_name()
                        or appointment.barber.user.username,
                        "price": appointment.price_at_booking
                        or appointment.service.price,
                        "payment_method": appointment.get_payment_method_display(),
                        "payment_status": appointment.get_payment_status_display(),
                        "change_due": appointment.change_due,
                        "loyalty_redeemed": appointment.loyalty_redeemed,
                    }
                    for appointment in appointments
                ],
            }
        )

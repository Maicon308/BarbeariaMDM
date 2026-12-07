from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django_filters.rest_framework import DjangoFilterBackend
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .availability import get_available_slots
from .filters import AppointmentFilter
from .models import Appointment, Barbershop, Client, Membership
from .serializers import PublicAppointmentSerializer, PublicBarbershopSerializer
from .realtime import publish_availability_change
from .staff_serializers import StaffAppointmentSerializer, StaffAppointmentStatusSerializer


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
                if not created:
                    client.name = data["customer_name"]
                    if data.get("cpf"):
                        client.cpf = data["cpf"]
                    client.save(update_fields=["name", "cpf"])

                appointment = Appointment.objects.create(
                    barbershop=barbershop,
                    client=client,
                    service=service,
                    barber=chosen_barber,
                    starts_at=starts_at,
                    ends_at=ends_at,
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

        appointment = get_object_or_404(appointments, pk=appointment_id)
        previous_status = appointment.status
        serializer = StaffAppointmentStatusSerializer(
            appointment, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        appointment = serializer.save()
        if appointment.status != previous_status:
            service_date = appointment.starts_at.astimezone(
                ZoneInfo(membership.barbershop.timezone)
            ).date().isoformat()
            transaction.on_commit(
                lambda: publish_availability_change(
                    membership.barbershop.slug, service_date
                )
            )
        return Response(StaffAppointmentSerializer(appointment).data)

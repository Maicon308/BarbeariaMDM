from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth.hashers import check_password
from django.db.models import Avg, Count
from django.utils import timezone
from rest_framework import serializers

from .models import Appointment, Barbershop, Client, CustomerAccount, Membership, Service


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ["id", "name", "description", "duration_minutes", "price", "is_featured"]


class PublicBarbershopSerializer(serializers.ModelSerializer):
    services = serializers.SerializerMethodField()
    barbers = serializers.SerializerMethodField()
    reviews = serializers.SerializerMethodField()
    rating_average = serializers.SerializerMethodField()

    class Meta:
        model = Barbershop
        fields = [
            "name", "slug", "phone", "address", "timezone", "services",
            "barbers", "reviews", "rating_average",
        ]

    def get_services(self, barbershop):
        return ServiceSerializer(
            barbershop.services.filter(is_active=True), many=True
        ).data

    def get_barbers(self, barbershop):
        members = Membership.objects.filter(
            barbershop=barbershop,
            role=Membership.Role.BARBER,
            is_active=True,
            user__is_active=True,
        ).select_related("user")
        ratings = {
            row["barber_id"]: row
            for row in Appointment.objects.filter(
                barbershop=barbershop,
                rating__isnull=False,
            ).values("barber_id").annotate(average=Avg("rating"), count=Count("rating"))
        }
        results = []
        for member in members:
            rating = ratings.get(member.pk, {})
            results.append(
                {
                    "id": member.pk,
                    "name": member.user.get_full_name() or member.user.username,
                    "rating_average": round(rating["average"], 1) if rating["average"] else None,
                    "rating_count": rating["count"],
                }
            )
        return results

    def get_reviews(self, barbershop):
        return [
            {
                "rating": appointment.rating,
                "review": appointment.review,
                "service": appointment.service.name,
                "barber": appointment.barber.user.get_full_name()
                or appointment.barber.user.username,
                "completed_at": appointment.completed_at,
            }
            for appointment in barbershop.appointments.filter(
                rating__isnull=False
            ).select_related("service", "barber__user").order_by("-completed_at")[:6]
        ]

    def get_rating_average(self, barbershop):
        value = barbershop.appointments.filter(rating__isnull=False).aggregate(
            average=Avg("rating")
        )["average"]
        return round(value, 1) if value else None


class PublicAppointmentSerializer(serializers.Serializer):
    service_id = serializers.IntegerField(min_value=1)
    starts_at = serializers.DateTimeField()
    customer_name = serializers.CharField(max_length=120, trim_whitespace=True)
    phone = serializers.RegexField(r"^[0-9+() .-]{8,20}$")
    cpf = serializers.CharField(max_length=14, required=False, allow_blank=True)
    customer_password = serializers.CharField(
        max_length=128, required=False, allow_blank=True, write_only=True
    )
    barber_id = serializers.IntegerField(min_value=1, required=False)

    def validate_customer_name(self, value):
        if len(value.strip()) < 2:
            raise serializers.ValidationError("Informe seu nome completo.")
        return value.strip()

    def validate_phone(self, value):
        digits = "".join(character for character in value if character.isdigit())
        if not 8 <= len(digits) <= 15:
            raise serializers.ValidationError(
                "Informe um telefone com DDD e até 15 dígitos."
            )
        return digits

    def validate_cpf(self, value):
        digits = "".join(character for character in value if character.isdigit())
        if not value:
            return ""
        if len(digits) != 11 or len(set(digits)) == 1:
            raise serializers.ValidationError("Informe um CPF válido.")

        numbers = [int(digit) for digit in digits]
        for length in (9, 10):
            weight = length + 1
            check_digit = (
                sum(
                    number * (weight - index)
                    for index, number in enumerate(numbers[:length])
                )
                * 10
            ) % 11
            if check_digit == 10:
                check_digit = 0
            if check_digit != numbers[length]:
                raise serializers.ValidationError("Informe um CPF válido.")
        return digits

    def validate(self, attrs):
        barbershop = self.context["barbershop"]
        service = barbershop.services.filter(
            pk=attrs["service_id"], is_active=True
        ).first()
        if service is None:
            raise serializers.ValidationError({"service_id": "Serviço indisponível."})

        if attrs["starts_at"] <= timezone.now():
            raise serializers.ValidationError(
                {"starts_at": "Escolha um horário futuro."}
            )

        try:
            ZoneInfo(barbershop.timezone)
        except ZoneInfoNotFoundError as error:
            raise serializers.ValidationError(
                {"starts_at": "O fuso horário da barbearia está inválido."}
            ) from error

        attrs["service"] = service
        password = attrs.get("customer_password", "")
        if password and len(password) < 8:
            raise serializers.ValidationError(
                {"customer_password": "Use uma senha com pelo menos 8 caracteres."}
            )
        existing_client = Client.objects.filter(
            barbershop=barbershop, phone=attrs["phone"]
        ).first()
        existing_account = CustomerAccount.objects.filter(phone=attrs["phone"]).first()
        authenticated_account = self.context.get("authenticated_customer")
        authenticated_client = self.context.get("authenticated_client")
        account_is_authenticated = existing_account and (
            existing_account.pk == getattr(authenticated_account, "pk", None)
        )
        local_is_authenticated = existing_client and (
            existing_client.pk == getattr(authenticated_client, "pk", None)
        )
        account_password_ok = bool(
            existing_account
            and existing_account.password_hash
            and password
            and check_password(password, existing_account.password_hash)
        )
        local_password_ok = bool(
            existing_client
            and existing_client.password_hash
            and password
            and check_password(password, existing_client.password_hash)
        )
        if existing_account and existing_account.password_hash and not (
            account_is_authenticated or local_is_authenticated or account_password_ok or local_password_ok
        ):
            raise serializers.ValidationError(
                {"customer_password": "Informe a senha da sua conta de cliente."}
            )
        if existing_client and existing_client.password_hash and not (
            local_is_authenticated or local_password_ok or account_is_authenticated or account_password_ok
        ):
            raise serializers.ValidationError(
                {"customer_password": "Informe a senha da sua conta de cliente."}
            )
        if not existing_account and not existing_client and not password and not authenticated_account:
            raise serializers.ValidationError(
                {"customer_password": "Crie uma senha para acompanhar seus atendimentos na plataforma."}
            )
        return attrs

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth.hashers import check_password
from django.utils import timezone
from rest_framework import serializers

from .models import Appointment, Barbershop, Client, Service


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ["id", "name", "description", "duration_minutes", "price"]


class PublicBarbershopSerializer(serializers.ModelSerializer):
    services = serializers.SerializerMethodField()

    class Meta:
        model = Barbershop
        fields = ["name", "slug", "phone", "address", "timezone", "services"]

    def get_services(self, barbershop):
        return ServiceSerializer(
            barbershop.services.filter(is_active=True), many=True
        ).data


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
        if existing_client and existing_client.password_hash:
            if not password or not check_password(password, existing_client.password_hash):
                raise serializers.ValidationError(
                    {"customer_password": "Informe a senha da sua conta de cliente."}
                )
        return attrs

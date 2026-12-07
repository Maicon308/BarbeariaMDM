from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Appointment


class StaffAppointmentSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    phone = serializers.CharField(source="client.phone", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    barber_name = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    payment_method_display = serializers.CharField(
        source="get_payment_method_display", read_only=True
    )
    payment_status_display = serializers.CharField(
        source="get_payment_status_display", read_only=True
    )
    client_loyalty_stamps = serializers.IntegerField(
        source="client.loyalty_stamps", read_only=True
    )
    client_loyalty_rewards = serializers.IntegerField(
        source="client.loyalty_rewards", read_only=True
    )

    class Meta:
        model = Appointment
        fields = [
            "id",
            "starts_at",
            "ends_at",
            "completed_at",
            "status",
            "client_name",
            "phone",
            "service_name",
            "price",
            "barber_name",
            "payment_method",
            "payment_method_display",
            "payment_status",
            "payment_status_display",
            "amount_received",
            "change_due",
            "loyalty_redeemed",
            "client_loyalty_stamps",
            "client_loyalty_rewards",
        ]

    def get_barber_name(self, appointment):
        return appointment.barber.user.get_full_name() or appointment.barber.user.username

    def get_price(self, appointment):
        return appointment.price_at_booking or appointment.service.price


class StaffAppointmentStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Appointment.Status.choices, required=False)
    payment_method = serializers.ChoiceField(
        choices=Appointment.PaymentMethod.choices, required=False
    )
    amount_received = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=0, required=False, allow_null=True
    )

    def validate(self, attrs):
        appointment = self.instance
        next_status = attrs.get("status", appointment.status)
        if appointment.status == Appointment.Status.COMPLETED:
            raise serializers.ValidationError(
                {"status": "Um atendimento finalizado não pode ser alterado."}
            )
        if next_status == Appointment.Status.COMPLETED and not attrs.get("payment_method"):
            raise serializers.ValidationError(
                {"payment_method": "Selecione como o atendimento foi pago."}
            )
        if next_status != Appointment.Status.COMPLETED and (
            "payment_method" in attrs or "amount_received" in attrs
        ):
            raise serializers.ValidationError(
                {"payment_method": "Informe o pagamento ao concluir o atendimento."}
            )
        return attrs


class BarberCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, trim_whitespace=True)
    username = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(min_length=8, max_length=128, write_only=True)

    def validate_username(self, value):
        if get_user_model().objects.filter(username=value).exists():
            raise serializers.ValidationError("Esse usuário já está em uso.")
        return value


class BarberUpdateSerializer(serializers.Serializer):
    is_active = serializers.BooleanField(required=False)
    password = serializers.CharField(
        min_length=8, max_length=128, required=False, write_only=True
    )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Informe o que deseja atualizar.")
        return attrs

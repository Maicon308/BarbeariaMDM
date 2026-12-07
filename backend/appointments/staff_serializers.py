from rest_framework import serializers

from .models import Appointment


class StaffAppointmentSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    phone = serializers.CharField(source="client.phone", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    price = serializers.DecimalField(
        source="service.price", max_digits=8, decimal_places=2, read_only=True
    )
    barber_name = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id",
            "starts_at",
            "ends_at",
            "status",
            "client_name",
            "phone",
            "service_name",
            "price",
            "barber_name",
        ]

    def get_barber_name(self, appointment):
        return appointment.barber.user.get_full_name() or appointment.barber.user.username


class StaffAppointmentStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Appointment
        fields = ["status"]

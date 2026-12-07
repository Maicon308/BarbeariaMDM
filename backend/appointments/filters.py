from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import django_filters
from django.utils import timezone

from .models import Appointment


class AppointmentFilter(django_filters.FilterSet):
    date = django_filters.DateFilter(method="filter_service_date")

    class Meta:
        model = Appointment
        fields = ["status"]

    def filter_service_date(self, queryset, name, value):
        shop_timezone = ZoneInfo(self.request.barbershop.timezone)
        local_start = timezone.make_aware(datetime.combine(value, time.min), shop_timezone)
        local_end = local_start + timedelta(days=1)
        return queryset.filter(starts_at__gte=local_start, starts_at__lt=local_end)

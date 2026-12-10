import logging
import os
import time
from datetime import timedelta

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.utils import timezone

from appointments.models import Appointment
from notifications.models import NotificationOutbox
from notifications.services import enqueue_notification


logger = logging.getLogger("notifications.worker")


def _message(notification):
    data = notification.payload
    if notification.template == "pix_receipt":
        return (
            f"Pagamento Pix confirmado para {data.get('shop_name', 'sua barbearia')}. "
            f"Plano {data.get('plan_name', '')}: R$ {data.get('amount', '0.00')}."
        )
    appointment = data.get("appointment", "seu agendamento")
    if notification.template == "appointment_reminder":
        return f"Lembrete: você tem um atendimento em {appointment}."
    return f"Agendamento confirmado para {appointment}."


def _deliver(notification):
    message = _message(notification)
    if notification.channel == NotificationOutbox.Channel.EMAIL:
        send_mail(
            subject="Barbearia MDM - atualização do seu atendimento",
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[notification.recipient],
            fail_silently=False,
        )
        return
    endpoint = os.getenv("WHATSAPP_API_URL", "").rstrip("/")
    instance = os.getenv("WHATSAPP_INSTANCE", "").strip()
    api_key = os.getenv("WHATSAPP_API_KEY", "").strip()
    if not endpoint or not instance or not api_key:
        raise RuntimeError("Evolution API não configurada.")
    response = requests.post(
        f"{endpoint}/message/sendText/{instance}",
        json={"number": notification.recipient, "text": message},
        headers={"apikey": api_key},
        timeout=(5, 20),
    )
    response.raise_for_status()


def enqueue_due_appointment_reminders():
    now = timezone.now()
    starts_after = now + timedelta(hours=23, minutes=45)
    starts_before = now + timedelta(hours=24, minutes=15)
    appointments = Appointment.objects.filter(
        starts_at__gte=starts_after,
        starts_at__lt=starts_before,
        status__in=[Appointment.Status.BOOKED, Appointment.Status.CONFIRMED],
    ).select_related("barbershop", "client", "service")
    for appointment in appointments.iterator():
        when = timezone.localtime(appointment.starts_at).strftime("%d/%m/%Y às %H:%M")
        enqueue_notification(
            channel=NotificationOutbox.Channel.WHATSAPP,
            recipient=appointment.client.phone,
            template="appointment_reminder",
            payload={"appointment": when, "service": appointment.service.name},
            idempotency_key=f"appointment-reminder:{appointment.pk}",
            barbershop=appointment.barbershop,
        )


class Command(BaseCommand):
    help = "Processa a outbox durável de notificações e agenda lembretes."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Processa um lote e encerra.")
        parser.add_argument("--sleep", type=float, default=2.0)

    def handle(self, *args, **options):
        while True:
            enqueue_due_appointment_reminders()
            count = self.process_batch()
            if options["once"]:
                self.stdout.write(f"Notificações processadas: {count}")
                return
            time.sleep(max(0.5, options["sleep"]))

    def process_batch(self):
        now = timezone.now()
        stale_processing = now - timedelta(minutes=10)
        with transaction.atomic():
            NotificationOutbox.objects.filter(
                status=NotificationOutbox.Status.PROCESSING,
                processing_at__lt=stale_processing,
            ).update(status=NotificationOutbox.Status.PENDING)
            queryset = NotificationOutbox.objects.filter(
                status=NotificationOutbox.Status.PENDING, available_at__lte=now
            ).order_by("created_at")
            if connection.features.has_select_for_update:
                queryset = queryset.select_for_update(
                    skip_locked=connection.features.has_select_for_update_skip_locked
                )
            notifications = list(queryset[:50])
            for notification in notifications:
                notification.status = NotificationOutbox.Status.PROCESSING
                notification.processing_at = now
                notification.attempts += 1
                notification.save(update_fields=["status", "processing_at", "attempts"])
        for notification in notifications:
            try:
                _deliver(notification)
            except Exception as error:
                logger.exception("Falha ao enviar notificação id=%s", notification.pk)
                notification.last_error = str(error)[:255]
                if notification.attempts >= 6:
                    notification.status = NotificationOutbox.Status.FAILED
                else:
                    notification.status = NotificationOutbox.Status.PENDING
                    notification.available_at = timezone.now() + timedelta(minutes=2 ** notification.attempts)
                notification.save(update_fields=["last_error", "status", "available_at"])
            else:
                notification.status = NotificationOutbox.Status.SENT
                notification.sent_at = timezone.now()
                notification.last_error = ""
                notification.save(update_fields=["status", "sent_at", "last_error"])
        return len(notifications)

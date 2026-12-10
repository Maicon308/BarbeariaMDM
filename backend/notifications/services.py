import logging

from django.db import IntegrityError

from .models import NotificationOutbox


logger = logging.getLogger("notifications")


def enqueue_notification(*, channel, recipient, template, payload, idempotency_key, barbershop=None):
    try:
        notification, created = NotificationOutbox.objects.get_or_create(
            idempotency_key=idempotency_key,
            defaults={
                "channel": channel,
                "recipient": recipient,
                "template": template,
                "payload": payload,
                "barbershop": barbershop,
            },
        )
    except IntegrityError:
        notification = NotificationOutbox.objects.get(idempotency_key=idempotency_key)
        created = False
    if created:
        logger.info("Notificação adicionada à outbox: id=%s channel=%s", notification.pk, channel)
    return notification

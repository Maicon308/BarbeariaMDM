from django.db import models


class NotificationOutbox(models.Model):
    class Channel(models.TextChoices):
        EMAIL = "email", "E-mail"
        WHATSAPP = "whatsapp", "WhatsApp"

    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        PROCESSING = "processing", "Em processamento"
        SENT = "sent", "Enviada"
        FAILED = "failed", "Falhou"

    barbershop = models.ForeignKey(
        "appointments.Barbershop",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
        verbose_name="barbearia",
    )
    channel = models.CharField("Canal", max_length=12, choices=Channel.choices)
    recipient = models.CharField("Destinatário", max_length=180)
    template = models.CharField("Modelo", max_length=64)
    payload = models.JSONField("Conteúdo", default=dict, blank=True)
    idempotency_key = models.CharField("Chave de idempotência", max_length=160, unique=True)
    status = models.CharField("Situação", max_length=12, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField("Tentativas", default=0)
    last_error = models.CharField("Último erro", max_length=255, blank=True)
    created_at = models.DateTimeField("Criada em", auto_now_add=True)
    available_at = models.DateTimeField("Disponível em", auto_now_add=True)
    processing_at = models.DateTimeField("Processada em", null=True, blank=True)
    sent_at = models.DateTimeField("Enviada em", null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["status", "available_at"])]
        verbose_name = "notificação na fila"
        verbose_name_plural = "fila de notificações"

    def __str__(self):
        return f"{self.get_channel_display()} para {self.recipient} ({self.get_status_display()})"


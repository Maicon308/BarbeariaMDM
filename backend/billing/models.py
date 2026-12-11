import uuid

from django.db import models


class PixCharge(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Aguardando pagamento"
        PAID = "paid", "Pago"
        EXPIRED = "expired", "Expirado"
        CANCELLED = "cancelled", "Cancelado"

    order = models.OneToOneField(
        "appointments.SubscriptionOrder",
        on_delete=models.PROTECT,
        related_name="pix_charge",
        verbose_name="pedido de assinatura",
    )
    txid = models.CharField("Identificador da cobrança", max_length=35, unique=True)
    provider_payment_id = models.CharField(
        "ID do pagamento Mercado Pago", max_length=64, unique=True, null=True, blank=True
    )
    idempotency_key = models.CharField(
        "Chave de idempotência",
        max_length=36,
        unique=True,
        default=uuid.uuid4,
        editable=False,
    )
    amount = models.DecimalField("Valor", max_digits=8, decimal_places=2)
    pix_copy_paste = models.TextField("Pix Copia e Cola")
    qr_code_base64 = models.TextField("QR Code em Base64", blank=True)
    status = models.CharField("Situação", max_length=12, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField("Expira em", null=True, blank=True)
    end_to_end_id = models.CharField("Identificador da transação", max_length=36, null=True, blank=True, unique=True)
    paid_at = models.DateTimeField("Pago em", null=True, blank=True)
    created_at = models.DateTimeField("Criada em", auto_now_add=True)
    updated_at = models.DateTimeField("Atualizada em", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]
        verbose_name = "cobrança Pix"
        verbose_name_plural = "cobranças Pix"

    def __str__(self):
        return f"Pix {self.txid} ({self.get_status_display()})"


class PixWebhookEvent(models.Model):
    charge = models.ForeignKey(
        PixCharge, on_delete=models.PROTECT, related_name="webhook_events", verbose_name="Cobrança Pix"
    )
    txid = models.CharField("Identificador da cobrança", max_length=35, db_index=True)
    payment_id = models.CharField("ID do pagamento", max_length=64, unique=True, null=True, blank=True)
    end_to_end_id = models.CharField(
        "Identificador Pix anterior", max_length=36, null=True, blank=True, unique=True
    )
    payload_digest = models.CharField("Resumo do evento", max_length=64)
    received_at = models.DateTimeField("Recebido em", auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]
        verbose_name = "evento de webhook Pix"
        verbose_name_plural = "eventos de webhook Pix"

    def __str__(self):
        return f"Evento Pix {self.txid} ({self.received_at:%d/%m/%Y %H:%M})"


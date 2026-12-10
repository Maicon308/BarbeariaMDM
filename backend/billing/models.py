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
    )
    txid = models.CharField(max_length=35, unique=True)
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    pix_copy_paste = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField(null=True, blank=True)
    end_to_end_id = models.CharField(max_length=36, null=True, blank=True, unique=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"Pix {self.txid} ({self.status})"


class PixWebhookEvent(models.Model):
    charge = models.ForeignKey(PixCharge, on_delete=models.PROTECT, related_name="webhook_events")
    txid = models.CharField(max_length=35, db_index=True)
    end_to_end_id = models.CharField(max_length=36, unique=True)
    payload_digest = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]


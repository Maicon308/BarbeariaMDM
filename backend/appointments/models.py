from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class Barbershop(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=80, unique=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=255, blank=True)
    timezone = models.CharField(max_length=64, default="America/Sao_Paulo")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "barbearia"
        verbose_name_plural = "barbearias"

    def __str__(self):
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Dono"
        ADMIN = "admin", "Administrador"
        BARBER = "barber", "Barbeiro"
        RECEPTION = "reception", "Recepção"

    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="barbershop_memberships"
    )
    role = models.CharField(max_length=12, choices=Role.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["user__first_name", "user__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["barbershop", "user"], name="unique_barbershop_membership"
            )
        ]
        verbose_name = "vínculo de equipe"
        verbose_name_plural = "equipe"

    def __str__(self):
        return f"{self.user} — {self.barbershop} ({self.get_role_display()})"


class BusinessHour(models.Model):
    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="business_hours"
    )
    weekday = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(6)],
        help_text="0 = segunda-feira; 6 = domingo",
    )
    opens_at = models.TimeField()
    closes_at = models.TimeField()
    is_closed = models.BooleanField(default=False)

    class Meta:
        ordering = ["weekday"]
        constraints = [
            models.UniqueConstraint(
                fields=["barbershop", "weekday"], name="unique_shop_weekday_hours"
            ),
            models.CheckConstraint(
                condition=Q(closes_at__gt=models.F("opens_at")) | Q(is_closed=True),
                name="shop_hours_close_after_open",
            ),
        ]

    def __str__(self):
        return f"{self.barbershop} — dia {self.weekday}"


class BarberHour(models.Model):
    membership = models.ForeignKey(
        Membership, on_delete=models.CASCADE, related_name="working_hours"
    )
    weekday = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(6)]
    )
    starts_at = models.TimeField()
    ends_at = models.TimeField()
    is_off = models.BooleanField(default=False)

    class Meta:
        ordering = ["weekday"]
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "weekday"], name="unique_barber_weekday_hours"
            ),
            models.CheckConstraint(
                condition=Q(ends_at__gt=models.F("starts_at")) | Q(is_off=True),
                name="barber_hours_end_after_start",
            ),
        ]


class Service(models.Model):
    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="services"
    )
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True)
    duration_minutes = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(5), MaxValueValidator(480)]
    )
    price = models.DecimalField(max_digits=8, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["barbershop", "name"], name="unique_service_name_per_shop"
            ),
            models.CheckConstraint(condition=Q(price__gte=0), name="service_price_nonnegative"),
        ]

    def __str__(self):
        return f"{self.name} — {self.barbershop}"


class Client(models.Model):
    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="clients"
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    cpf = models.CharField(max_length=11, blank=True)
    password_hash = models.CharField(max_length=128, blank=True)
    loyalty_stamps = models.PositiveSmallIntegerField(default=0)
    loyalty_rewards = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["barbershop", "phone"], name="unique_client_phone_per_shop"
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.phone})"

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False


class Appointment(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Reservado"
        CONFIRMED = "confirmed", "Confirmado"
        COMPLETED = "completed", "Concluído"
        CANCELLED = "cancelled", "Cancelado"
        NO_SHOW = "no_show", "Não compareceu"

    class PaymentMethod(models.TextChoices):
        PIX = "pix", "Pix"
        CARD = "card", "Cartão"
        CHECK = "check", "Cheque"
        CASH = "cash", "Dinheiro"
        LOYALTY = "loyalty", "Cartão fidelidade"

    class PaymentStatus(models.TextChoices):
        PENDING = "pending", "Pendente"
        PAID = "paid", "Pago"

    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.PROTECT, related_name="appointments"
    )
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="appointments")
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="appointments")
    barber = models.ForeignKey(
        Membership,
        on_delete=models.PROTECT,
        related_name="appointments",
        limit_choices_to={"role": Membership.Role.BARBER},
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    price_at_booking = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.BOOKED
    )
    payment_method = models.CharField(
        max_length=12, choices=PaymentMethod.choices, blank=True
    )
    payment_status = models.CharField(
        max_length=12, choices=PaymentStatus.choices, default=PaymentStatus.PENDING
    )
    amount_received = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    change_due = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    loyalty_redeemed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]
        indexes = [
            models.Index(fields=["barbershop", "starts_at"]),
            models.Index(fields=["barber", "starts_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=models.F("starts_at")),
                name="appointment_end_after_start",
            )
        ]

    def __str__(self):
        return f"{self.client} — {self.starts_at:%d/%m/%Y %H:%M}"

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


class SubscriptionPlan(models.Model):
    class Code(models.TextChoices):
        TRIAL_7 = "trial_7", "Teste de 7 dias"
        STARTER = "starter", "Starter"
        PRO = "pro", "Pro"
        MASTER = "master", "Master"
        MONTHS_6 = "months_6", "6 meses"
        YEAR_1 = "year_1", "1 ano"
        YEARS_3 = "years_3", "3 anos"

    code = models.CharField(max_length=16, choices=Code.choices, unique=True)
    name = models.CharField(max_length=80)
    duration_days = models.PositiveSmallIntegerField()
    price = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    barber_limit = models.PositiveSmallIntegerField(null=True, blank=True)
    is_trial = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "duration_days"]

    def __str__(self):
        return self.name


class ShopSubscription(models.Model):
    class Source(models.TextChoices):
        TRIAL = "trial", "Teste gratuito"
        PIX = "pix", "Pix"
        LICENSE = "license", "Chave de licença"

    barbershop = models.OneToOneField(
        Barbershop, on_delete=models.CASCADE, related_name="subscription"
    )
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    source = models.CharField(max_length=12, choices=Source.choices)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_active(self):
        from django.utils import timezone

        return self.ends_at > timezone.now()

    def __str__(self):
        return f"{self.barbershop} — {self.plan}"


class LicenseKey(models.Model):
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    key_digest = models.CharField(max_length=64, unique=True)
    key_hint = models.CharField(max_length=12)
    is_active = models.BooleanField(default=True)
    assigned_to = models.ForeignKey(
        Barbershop, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="issued_license_keys",
    )
    order = models.OneToOneField(
        "SubscriptionOrder", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="license_key",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    activated_by = models.ForeignKey(
        Barbershop, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="activated_license_keys",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.plan} — {self.key_hint}"


class SubscriptionOrder(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Aguardando Pix"
        PAID = "paid", "Pagamento confirmado"
        CANCELLED = "cancelled", "Cancelado"

    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="subscription_orders"
    )
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    email_delivery_error = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]


class PlatformBillingSettings(models.Model):
    pix_key = models.CharField(max_length=180, blank=True)
    pix_recipient = models.CharField(max_length=120, blank=True)
    pix_city = models.CharField(max_length=80, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "Configuração de cobrança"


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
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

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


class ChairRentalOffer(models.Model):
    barbershop = models.OneToOneField(
        Barbershop, on_delete=models.CASCADE, related_name="chair_rental_offer"
    )
    seats_available = models.PositiveSmallIntegerField(default=0)
    day_price = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    week_price = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    month_price = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    year_price = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    is_active = models.BooleanField(default=False)
    notes = models.CharField(max_length=500, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(day_price__gte=0), name="chair_offer_day_price_nonnegative"),
            models.CheckConstraint(condition=Q(week_price__gte=0), name="chair_offer_week_price_nonnegative"),
            models.CheckConstraint(condition=Q(month_price__gte=0), name="chair_offer_month_price_nonnegative"),
            models.CheckConstraint(condition=Q(year_price__gte=0), name="chair_offer_year_price_nonnegative"),
        ]

    def __str__(self):
        return f"Aluguel de cadeira - {self.barbershop}"


class ChairRentalRequest(models.Model):
    class Period(models.TextChoices):
        DAY = "day", "Dia"
        WEEK = "week", "Semana"
        MONTH = "month", "Mes"
        YEAR = "year", "Ano"

    class Status(models.TextChoices):
        PENDING = "pending", "Aguardando aprovacao"
        APPROVED = "approved", "Aprovado"
        REJECTED = "rejected", "Recusado"

    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="chair_rental_requests"
    )
    barber = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chair_rental_requests"
    )
    period = models.CharField(max_length=8, choices=Period.choices)
    units = models.PositiveSmallIntegerField(default=1)
    starts_on = models.DateField()
    ends_on = models.DateField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="decided_chair_rentals",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(ends_on__gte=models.F("starts_on")), name="chair_rental_end_after_start"),
            models.CheckConstraint(condition=Q(amount__gte=0), name="chair_rental_amount_nonnegative"),
        ]

    def __str__(self):
        return f"{self.barber} - {self.barbershop} ({self.starts_on} a {self.ends_on})"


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
    is_featured = models.BooleanField(default=False)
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


class CustomerAccount(models.Model):
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, unique=True)
    cpf = models.CharField(max_length=11, blank=True)
    password_hash = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    def __str__(self):
        return f"{self.name} ({self.phone})"


class Client(models.Model):
    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="clients"
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    cpf = models.CharField(max_length=11, blank=True)
    password_hash = models.CharField(max_length=128, blank=True)
    account = models.ForeignKey(
        CustomerAccount, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shop_profiles",
    )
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
    rating = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    review = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]
        indexes = [
            models.Index(fields=["barbershop", "starts_at", "status"]),
            models.Index(fields=["barber", "starts_at", "status"]),
            models.Index(fields=["starts_at", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=models.F("starts_at")),
                name="appointment_end_after_start",
            )
        ]

    def __str__(self):
        return f"{self.client} — {self.starts_at:%d/%m/%Y %H:%M}"


class LoyaltyStamp(models.Model):
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="loyalty_card_stamps")
    appointment = models.OneToOneField(
        Appointment, on_delete=models.CASCADE, related_name="loyalty_stamp"
    )
    cycle_number = models.PositiveIntegerField()
    stamp_number = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(10)]
    )
    earned_at = models.DateTimeField()

    class Meta:
        ordering = ["cycle_number", "stamp_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["client", "cycle_number", "stamp_number"],
                name="unique_loyalty_stamp_in_cycle",
            )
        ]


class AuditLog(models.Model):
    barbershop = models.ForeignKey(
        Barbershop,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="barbershop_audit_logs",
    )
    action = models.CharField(max_length=80)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["barbershop", "created_at"]),
            models.Index(fields=["action", "created_at"]),
        ]

    def __str__(self):
        return f"{self.action} @ {self.created_at:%Y-%m-%d %H:%M}"

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class Barbershop(models.Model):
    name = models.CharField("Nome", max_length=120)
    slug = models.SlugField("Endereço público", max_length=80, unique=True)
    phone = models.CharField("Telefone", max_length=20, blank=True)
    address = models.CharField("Endereço", max_length=255, blank=True)
    timezone = models.CharField("Fuso horário", max_length=64, default="America/Sao_Paulo")
    is_active = models.BooleanField("Ativa", default=True)
    created_at = models.DateTimeField("Criada em", auto_now_add=True)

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

    code = models.CharField("Código", max_length=16, choices=Code.choices, unique=True)
    name = models.CharField("Nome", max_length=80)
    duration_days = models.PositiveSmallIntegerField("Duração (dias)")
    price = models.DecimalField("Preço", max_digits=8, decimal_places=2, default=0)
    barber_limit = models.PositiveSmallIntegerField("Limite de barbeiros", null=True, blank=True)
    is_trial = models.BooleanField("Plano de teste", default=False)
    is_active = models.BooleanField("Ativo", default=True)
    display_order = models.PositiveSmallIntegerField("Ordem de exibição", default=0)

    class Meta:
        ordering = ["display_order", "duration_days"]
        verbose_name = "plano de assinatura"
        verbose_name_plural = "planos de assinatura"

    def __str__(self):
        return self.name


class ShopSubscription(models.Model):
    class Source(models.TextChoices):
        TRIAL = "trial", "Teste gratuito"
        PIX = "pix", "Pix"
        LICENSE = "license", "Chave de licença"

    barbershop = models.OneToOneField(
        Barbershop, on_delete=models.CASCADE, related_name="subscription", verbose_name="barbearia"
    )
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, verbose_name="plano")
    source = models.CharField("Origem", max_length=12, choices=Source.choices)
    starts_at = models.DateTimeField("Início em")
    ends_at = models.DateTimeField("Término em")
    updated_at = models.DateTimeField("Atualizada em", auto_now=True)

    class Meta:
        verbose_name = "assinatura da barbearia"
        verbose_name_plural = "assinaturas das barbearias"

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
        verbose_name = "chave de licença"
        verbose_name_plural = "chaves de licença"

    def __str__(self):
        return f"{self.plan} — {self.key_hint}"


class SubscriptionOrder(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Aguardando Pix"
        PAID = "paid", "Pagamento confirmado"
        CANCELLED = "cancelled", "Cancelado"

    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="subscription_orders", verbose_name="Barbearia"
    )
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, verbose_name="Plano")
    status = models.CharField("Situação", max_length=12, choices=Status.choices, default=Status.PENDING)
    amount = models.DecimalField("Valor", max_digits=8, decimal_places=2)
    created_at = models.DateTimeField("Criado em", auto_now_add=True)
    paid_at = models.DateTimeField("Pago em", null=True, blank=True)
    email_sent_at = models.DateTimeField("E-mail enviado em", null=True, blank=True)
    email_delivery_error = models.CharField("Erro no envio do e-mail", max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "pedido de assinatura"
        verbose_name_plural = "pedidos de assinatura"

    def __str__(self):
        return f"Pedido #{self.pk} — {self.barbershop.name} — {self.plan.name}"


class PlatformBillingSettings(models.Model):
    pix_key = models.CharField("Chave Pix", max_length=180, blank=True)
    pix_recipient = models.CharField("Nome do recebedor", max_length=120, blank=True)
    pix_city = models.CharField("Cidade", max_length=80, blank=True)
    updated_at = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "configuração de cobrança da plataforma"
        verbose_name_plural = "configurações de cobrança da plataforma"

    def __str__(self):
        return "Configuração de cobrança"


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Dono"
        ADMIN = "admin", "Administrador"
        BARBER = "barber", "Barbeiro"
        RECEPTION = "reception", "Recepção"

    barbershop = models.ForeignKey(
        Barbershop, on_delete=models.CASCADE, related_name="memberships", verbose_name="barbearia"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="barbershop_memberships", verbose_name="usuário"
    )
    role = models.CharField("Função", max_length=12, choices=Role.choices)
    is_active = models.BooleanField("Ativo", default=True)
    starts_at = models.DateTimeField("Início em", null=True, blank=True)
    expires_at = models.DateTimeField("Acesso até", null=True, blank=True)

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
        verbose_name = "oferta de aluguel de cadeira"
        verbose_name_plural = "ofertas de aluguel de cadeira"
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
        verbose_name = "solicitação de aluguel de cadeira"
        verbose_name_plural = "solicitações de aluguel de cadeira"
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
        verbose_name = "horário de funcionamento"
        verbose_name_plural = "horários de funcionamento"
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
        verbose_name = "horário do barbeiro"
        verbose_name_plural = "horários dos barbeiros"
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
        Barbershop, on_delete=models.CASCADE, related_name="services", verbose_name="barbearia"
    )
    name = models.CharField("Nome", max_length=100)
    description = models.CharField("Descrição", max_length=255, blank=True)
    duration_minutes = models.PositiveSmallIntegerField(
        "Duração (minutos)",
        validators=[MinValueValidator(5), MaxValueValidator(480)]
    )
    price = models.DecimalField("Preço", max_digits=8, decimal_places=2)
    is_featured = models.BooleanField("Em destaque", default=False)
    is_active = models.BooleanField("Ativo", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "serviço"
        verbose_name_plural = "serviços"
        constraints = [
            models.UniqueConstraint(
                fields=["barbershop", "name"], name="unique_service_name_per_shop"
            ),
            models.CheckConstraint(condition=Q(price__gte=0), name="service_price_nonnegative"),
        ]

    def __str__(self):
        return f"{self.name} — {self.barbershop}"


class CustomerAccount(models.Model):
    name = models.CharField("Nome", max_length=120)
    phone = models.CharField("Telefone", max_length=20, unique=True)
    cpf = models.CharField("CPF", max_length=11, blank=True)
    password_hash = models.CharField("Senha do portal", max_length=128, blank=True)
    created_at = models.DateTimeField("Criada em", auto_now_add=True)

    class Meta:
        verbose_name = "conta de cliente"
        verbose_name_plural = "contas de clientes"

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
        Barbershop, on_delete=models.CASCADE, related_name="clients", verbose_name="barbearia"
    )
    name = models.CharField("Nome", max_length=120)
    phone = models.CharField("Telefone", max_length=20)
    cpf = models.CharField("CPF", max_length=11, blank=True)
    password_hash = models.CharField("Hash da senha", max_length=128, blank=True)
    account = models.ForeignKey(
        CustomerAccount, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shop_profiles", verbose_name="conta do cliente",
    )
    loyalty_stamps = models.PositiveSmallIntegerField("Cortes carimbados", default=0)
    loyalty_rewards = models.PositiveSmallIntegerField("Recompensas resgatadas", default=0)
    created_at = models.DateTimeField("Criado em", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["barbershop", "phone"], name="unique_client_phone_per_shop"
            )
        ]
        verbose_name = "cliente"
        verbose_name_plural = "clientes"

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
        Barbershop, on_delete=models.PROTECT, related_name="appointments", verbose_name="barbearia"
    )
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="appointments", verbose_name="cliente")
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="appointments", verbose_name="serviço")
    barber = models.ForeignKey(
        Membership,
        on_delete=models.PROTECT,
        related_name="appointments",
        limit_choices_to={"role": Membership.Role.BARBER},
        verbose_name="barbeiro",
    )
    starts_at = models.DateTimeField("Início")
    ends_at = models.DateTimeField("Término")
    price_at_booking = models.DecimalField(
        "Preço no agendamento",
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    status = models.CharField(
        "Situação",
        max_length=12, choices=Status.choices, default=Status.BOOKED
    )
    payment_method = models.CharField(
        "Forma de pagamento",
        max_length=12, choices=PaymentMethod.choices, blank=True
    )
    payment_status = models.CharField(
        "Situação do pagamento",
        max_length=12, choices=PaymentStatus.choices, default=PaymentStatus.PENDING
    )
    amount_received = models.DecimalField(
        "Valor recebido",
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    change_due = models.DecimalField("Troco", max_digits=8, decimal_places=2, default=0)
    loyalty_redeemed = models.BooleanField("Recompensa de fidelidade resgatada", default=False)
    completed_at = models.DateTimeField("Concluído em", null=True, blank=True)
    paid_at = models.DateTimeField("Pago em", null=True, blank=True)
    rating = models.PositiveSmallIntegerField(
        "Avaliação",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    review = models.CharField("Comentário", max_length=500, blank=True)
    created_at = models.DateTimeField("Criado em", auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]
        verbose_name = "agendamento"
        verbose_name_plural = "agendamentos"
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
        verbose_name = "selo de fidelidade"
        verbose_name_plural = "selos de fidelidade"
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
        verbose_name = "registro de auditoria"
        verbose_name_plural = "registros de auditoria"
        indexes = [
            models.Index(fields=["barbershop", "created_at"]),
            models.Index(fields=["action", "created_at"]),
        ]

    def __str__(self):
        return f"{self.action} @ {self.created_at:%Y-%m-%d %H:%M}"

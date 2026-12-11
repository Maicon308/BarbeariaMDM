import hashlib
import logging
import secrets
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.views import APIView

from .models import (
    Barbershop,
    LicenseKey,
    Membership,
    PlatformBillingSettings,
    ShopSubscription,
    SubscriptionOrder,
    SubscriptionPlan,
)
from .audit import record_audit


logger = logging.getLogger(__name__)


def hash_license_key(value):
    normalized = "".join(character for character in value.upper() if character.isalnum())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def legacy_hash_license_key(value):
    normalized = "".join(value.upper().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def email_delivery_ready():
    return (
        "smtp.EmailBackend" in settings.EMAIL_BACKEND
        and bool(settings.EMAIL_HOST)
        and bool(settings.EMAIL_HOST_USER)
        and bool(settings.EMAIL_HOST_PASSWORD)
        and bool(settings.DEFAULT_FROM_EMAIL)
    )


def send_activation_email(order, owner, code):
    email_mode = "console" if "console.EmailBackend" in settings.EMAIL_BACKEND else "smtp"
    try:
        sent_count = send_mail(
            subject=f"Sua chave de ativacao - {order.barbershop.name}",
            message=(
                f"Ola,\n\n"
                f"Confirmamos o pagamento do plano {order.plan.name} para {order.barbershop.name}.\n\n"
                f"Sua chave de ativacao unica e:\n{code}\n\n"
                "Acesse a tela Assinatura com seu login de responsavel e cole a chave no campo de ativacao. "
                "Esta chave so pode ser usada uma vez.\n"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[owner.user.email],
            fail_silently=False,
        )
        email_sent = sent_count == 1 and email_mode == "smtp"
        if email_sent:
            return True, email_mode, ""
        if email_mode == "console":
            return False, email_mode, "SMTP nao configurado; mensagem impressa no terminal local."
        return False, email_mode, "O servidor SMTP nao aceitou a mensagem."
    except Exception:
        logger.exception("Falha ao enviar chave da assinatura para o pedido %s", order.pk)
        return False, email_mode, "Falha SMTP; confira a configuracao do servidor de e-mail."


def issue_license_key(plan, assigned_to=None, order=None):
    code = "-".join(secrets.token_hex(3).upper() for _ in range(4))
    LicenseKey.objects.create(
        plan=plan,
        key_digest=hash_license_key(code),
        key_hint=code[-8:],
        assigned_to=assigned_to,
        order=order,
    )
    return code


def billing_settings():
    return PlatformBillingSettings.objects.first()


def plan_payload(plan):
    return {
        "id": plan.pk,
        "code": plan.code,
        "name": plan.name,
        "duration_days": plan.duration_days,
        "price": str(plan.price),
        "barber_limit": plan.barber_limit,
        "is_trial": plan.is_trial,
        "is_active": plan.is_active,
    }


def pix_payload():
    settings = billing_settings()
    return {
        "pix_key": settings.pix_key if settings else "",
        "pix_recipient": settings.pix_recipient if settings else "",
        "pix_city": settings.pix_city if settings else "",
    }


def platform_billing_payload():
    return {**pix_payload(), "email_delivery_ready": email_delivery_ready()}


def owner_membership(request, slug):
    member = get_object_or_404(
        Membership.objects.select_related("barbershop", "user"),
        user=request.user,
        barbershop__slug=slug,
        barbershop__is_active=True,
        is_active=True,
    )
    if member.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
        raise PermissionDenied("Somente o dono pode alterar o plano da barbearia.")
    return member


def subscription_payload(shop):
    try:
        subscription = shop.subscription
    except ShopSubscription.DoesNotExist:
        subscription = None
    now = timezone.now()
    active = bool(subscription and subscription.ends_at > now)
    days_left = max(0, (subscription.ends_at.date() - now.date()).days) if active else 0
    paid_plan = bool(subscription and not subscription.plan.is_trial)
    show_countdown = active and paid_plan and days_left <= 7
    return {
        "is_active": active,
        "plan": plan_payload(subscription.plan) if subscription else None,
        "source": subscription.source if subscription else None,
        "expires_at": subscription.ends_at if show_countdown else None,
        "show_countdown": show_countdown,
        "days_remaining": days_left if show_countdown else None,
        "subscription_required": not active,
    }


class PublicPlansView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        plans = SubscriptionPlan.objects.filter(is_active=True)
        from billing.providers.mercadopago import is_configured

        return Response({
            "plans": [plan_payload(plan) for plan in plans],
            "pix": pix_payload(),
            "mercadopago_pix_enabled": is_configured(),
        })


class ShopOnboardingView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "shop_registration"

    def post(self, request):
        data = request.data
        name = str(data.get("name", "")).strip()
        owner_name = str(data.get("owner_name", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))
        phone = "".join(character for character in str(data.get("phone", "")) if character.isdigit())
        plan_code = str(data.get("plan_code", ""))
        slug = slugify(str(data.get("slug", "") or name))[:80]
        if len(name) < 2 or len(owner_name) < 2 or len(username) < 3 or not slug:
            raise ValidationError({"detail": "Informe o nome da barbearia, responsável e usuário."})
        if not email:
            raise ValidationError({"email": "Informe um e-mail valido."})
        try:
            validate_email(email)
        except DjangoValidationError as error:
            raise ValidationError({"email": "Informe um e-mail valido."})
        if len(password) < 8:
            raise ValidationError({"password": "A senha deve ter pelo menos 8 caracteres."})
        if len(phone) < 8:
            raise ValidationError({"phone": "Informe um telefone com DDD."})
        user_model = get_user_model()
        if user_model.objects.filter(username=username).exists():
            raise ValidationError({"username": "Esse usuário já está em uso."})
        if Barbershop.objects.filter(slug=slug).exists():
            raise ValidationError({"slug": "Esse identificador de barbearia já está em uso."})
        plan = get_object_or_404(SubscriptionPlan, code=plan_code, is_active=True)
        if not plan.is_trial and plan.price <= 0:
            raise ValidationError({"plan_code": "Este plano ainda não está disponível para venda."})
        try:
            password_validation.validate_password(password)
        except Exception as error:
            raise ValidationError({"password": list(getattr(error, "messages", [str(error)]))}) from error

        name_parts = owner_name.split(maxsplit=1)
        with transaction.atomic():
            user = user_model.objects.create_user(
                username=username,
                email=email,
                first_name=name_parts[0],
                last_name=name_parts[1] if len(name_parts) > 1 else "",
                password=password,
            )
            shop = Barbershop.objects.create(
                name=name,
                slug=slug,
                phone=phone,
                address=str(data.get("address", "")).strip(),
            )
            Membership.objects.create(
                barbershop=shop, user=user, role=Membership.Role.OWNER, is_active=True
            )
            refresh = RefreshToken.for_user(user)
            if plan.is_trial:
                now = timezone.now()
                ShopSubscription.objects.create(
                    barbershop=shop,
                    plan=plan,
                    source=ShopSubscription.Source.TRIAL,
                    starts_at=now,
                    ends_at=now + timedelta(days=plan.duration_days),
                )
                return Response(
                    {"shop_slug": shop.slug,
                "shop_name": shop.name,
                "access": str(refresh.access_token),
                "refresh": str(refresh), "trial_started": True, "message": "Seu teste de 7 dias começou. Entre para configurar a barbearia."},
                    status=status.HTTP_201_CREATED,
                )

            order = SubscriptionOrder.objects.create(
                barbershop=shop, plan=plan, amount=plan.price
            )
        from billing.providers.mercadopago import MercadoPagoApiError, is_configured

        automatic_pix_error = ""
        if is_configured():
            from billing.services import charge_payload, create_pix_charge

            try:
                charge = create_pix_charge(order, email, request=request)
            except MercadoPagoApiError as error:
                logger.warning(
                    "Falha ao criar Pix do Mercado Pago no cadastro order_id=%s: %s",
                    order.pk,
                    error,
                )
                automatic_pix_error = str(error)
            else:
                charge_data = charge_payload(charge)
                return Response(
                    {
                        "shop_slug": shop.slug,
                        "shop_name": shop.name,
                        "access": str(refresh.access_token),
                        "refresh": str(refresh),
                        "trial_started": False,
                        "order": {"id": order.pk, "status": order.status, "amount": str(order.amount)},
                        "pix": {
                            **pix_payload(),
                            "pix_copia_e_cola": charge.pix_copy_paste,
                            "qr_code_data_url": charge_data["qr_code_data_url"],
                        },
                        "email_delivery_ready": email_delivery_ready(),
                        "message": "Pague pelo QR Code ou Pix Copia e Cola. A chave de ativacao chega por e-mail apos a confirmacao.",
                    },
                    status=status.HTTP_201_CREATED,
                )
        return Response(
            {
                "shop_slug": shop.slug,
                "shop_name": shop.name,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "trial_started": False,
                "order": {"id": order.pk, "status": order.status, "amount": str(order.amount)},
                "pix": pix_payload(),
                "email_delivery_ready": email_delivery_ready(),
                "message": (
                    f"A cobrança automática falhou ({automatic_pix_error}). Use o Pix manual e aguarde a conferência."
                    if automatic_pix_error
                    else "Faça o Pix manual e aguarde a conferência. A chave será liberada após a confirmação."
                ),
            },
            status=status.HTTP_201_CREATED,
        )


def unique_shop_slug(value, *, exclude_id=None):
    base = slugify(value)[:80].strip("-") or "barbearia"
    candidate = base
    suffix = 2
    while Barbershop.objects.filter(slug=candidate).exclude(pk=exclude_id).exists():
        ending = f"-{suffix}"
        candidate = f"{base[:80 - len(ending)]}{ending}"
        suffix += 1
    return candidate


class PublicShopSlugAvailabilityView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "slug_check"

    def get(self, request):
        raw = str(request.query_params.get("slug", request.query_params.get("name", "")))
        candidate = slugify(raw)[:80].strip("-")
        if len(candidate) < 2:
            return Response({"slug": candidate, "available": False, "suggested_slug": ""})
        available = not Barbershop.objects.filter(slug=candidate).exists()
        return Response({
            "slug": candidate,
            "available": available,
            "suggested_slug": candidate if available else unique_shop_slug(candidate),
        })


class PublicShopRegistrationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "shop_registration"

    def post(self, request):
        data = request.data
        name = str(data.get("name", "")).strip()[:120]
        owner_name = str(data.get("owner_name", "")).strip()[:120]
        email = str(data.get("email", "")).strip().lower()
        username = str(data.get("username", "")).strip()[:150]
        password = str(data.get("password", ""))
        phone = "".join(character for character in str(data.get("phone", "")) if character.isdigit())[:20]
        address = str(data.get("address", "")).strip()[:255]
        requested_slug = slugify(str(data.get("slug", "") or name))[:80].strip("-")
        if len(name) < 2 or len(owner_name) < 2 or len(username) < 3:
            raise ValidationError({"detail": "Informe a barbearia, o responsÃ¡vel e um usuÃ¡rio vÃ¡lidos."})
        if len(requested_slug) < 2:
            requested_slug = slugify(name)[:80].strip("-") or "barbearia"
        try:
            validate_email(email)
        except DjangoValidationError as error:
            raise ValidationError({"email": "Informe um e-mail vÃ¡lido."}) from error
        if len(phone) < 8:
            raise ValidationError({"phone": "Informe um telefone com DDD."})
        if len(password) < 8:
            raise ValidationError({"password": "A senha deve ter pelo menos 8 caracteres."})
        user_model = get_user_model()
        if user_model.objects.filter(username=username).exists():
            raise ValidationError({"username": "Esse usuÃ¡rio jÃ¡ estÃ¡ em uso."})
        try:
            password_validation.validate_password(password)
        except DjangoValidationError as error:
            raise ValidationError({"password": list(error.messages)}) from error
        plan = get_object_or_404(SubscriptionPlan, code=SubscriptionPlan.Code.TRIAL_7, is_active=True)
        name_parts = owner_name.split(maxsplit=1)

        for attempt in range(5):
            slug = unique_shop_slug(requested_slug if attempt == 0 else f"{requested_slug}-{attempt + 1}")
            try:
                with transaction.atomic():
                    user = user_model.objects.create_user(
                        username=username,
                        email=email,
                        first_name=name_parts[0],
                        last_name=name_parts[1] if len(name_parts) > 1 else "",
                        password=password,
                    )
                    shop = Barbershop.objects.create(
                        name=name,
                        slug=slug,
                        phone=phone,
                        address=address,
                    )
                    Membership.objects.create(
                        barbershop=shop,
                        user=user,
                        role=Membership.Role.OWNER,
                        is_active=True,
                    )
                    now = timezone.now()
                    ShopSubscription.objects.create(
                        barbershop=shop,
                        plan=plan,
                        source=ShopSubscription.Source.TRIAL,
                        starts_at=now,
                        ends_at=now + timedelta(days=7),
                    )
                    refresh = RefreshToken.for_user(user)
                break
            except IntegrityError as error:
                if user_model.objects.filter(username=username).exists():
                    raise ValidationError({"username": "Esse usuÃ¡rio jÃ¡ estÃ¡ em uso."}) from error
                if attempt == 4:
                    raise ValidationError({"slug": "NÃ£o foi possÃ­vel reservar um identificador. Tente novamente."}) from error
        record_audit(
            "shop.created",
            request=request,
            barbershop=shop,
            actor=user,
            details={"slug": shop.slug, "trial_days": 7},
        )
        return Response(
            {
                "shop_slug": shop.slug,
                "shop_name": shop.name,
                "trial_started": True,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "message": "Seu teste gratuito de 7 dias comeÃ§ou.",
            },
            status=status.HTTP_201_CREATED,
        )


class OwnerSubscriptionView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "pix_charge"

    def get(self, request, slug):
        member = owner_membership(request, slug)
        shop = member.barbershop
        shop_orders = shop.subscription_orders.select_related("plan").prefetch_related("pix_charge").filter(
            status__in=[SubscriptionOrder.Status.PENDING, SubscriptionOrder.Status.PAID]
        )[:10]
        return Response(
            {
                "subscription": subscription_payload(shop),
                "owner_email": member.user.email,
                "shop_name": shop.name,
                "plans": [
                    plan_payload(plan)
                    for plan in SubscriptionPlan.objects.filter(is_active=True, is_trial=False, price__gt=0)
                ],
                "pix": pix_payload(),
                "email_delivery_ready": email_delivery_ready(),
                "orders": [
                    {
                        "id": order.pk,
                        "plan": order.plan.name,
                        "amount": str(order.amount),
                        "status": order.get_status_display(),
                        "status_code": order.status,
                        "created_at": order.created_at,
                        "paid_at": order.paid_at,
                        "email_sent_at": order.email_sent_at,
                        "email_delivery_error": order.email_delivery_error,
                        "pix_copy_paste": getattr(getattr(order, "pix_charge", None), "pix_copy_paste", ""),
                        "qr_code_data_url": self._order_qr(order),
                        "charge_status": getattr(getattr(order, "pix_charge", None), "status", ""),
                    }
                    for order in shop_orders
                ],
            }
        )

    @staticmethod
    def _order_qr(order):
        charge = getattr(order, "pix_charge", None)
        if not charge or not charge.pix_copy_paste:
            return ""
        from billing.services import charge_qr_data_url

        return charge_qr_data_url(charge)

    def post(self, request, slug):
        member = owner_membership(request, slug)
        email = str(request.data.get("owner_email", member.user.email)).strip().lower()
        if not email:
            raise ValidationError({"owner_email": "Informe o e-mail para receber a chave de ativacao."})
        try:
            validate_email(email)
        except DjangoValidationError as error:
            raise ValidationError({"owner_email": "Informe um e-mail valido."}) from error
        if member.user.email != email:
            member.user.email = email
            member.user.save(update_fields=["email"])
        plan_code = str(request.data.get("plan_code", ""))
        plan = get_object_or_404(
            SubscriptionPlan.objects.filter(is_active=True, is_trial=False, price__gt=0),
            code=plan_code,
        )
        order = SubscriptionOrder.objects.create(
            barbershop=member.barbershop,
            plan=plan,
            amount=plan.price,
        )
        from billing.providers.mercadopago import MercadoPagoApiError, is_configured

        if is_configured():
            from billing.services import charge_payload, create_pix_charge

            try:
                charge = create_pix_charge(order, email, request=request)
            except MercadoPagoApiError as error:
                logger.exception("Falha ao criar Pix order_id=%s", order.pk)
                return Response({"detail": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            return Response(
                {
                    **charge_payload(charge),
                    "email_delivery_ready": email_delivery_ready(),
                    "message": "Pague pelo QR Code ou código Pix; a assinatura será ativada automaticamente após a confirmação do Mercado Pago.",
                },
                status=status.HTTP_201_CREATED,
            )
        record_audit(
            "billing.order.created",
            request=request,
            barbershop=member.barbershop,
            details={"order_id": order.pk, "plan_code": plan.code, "amount": str(order.amount), "provider": "manual"},
        )
        return Response(
            {
                "id": order.pk,
                "plan": plan.name,
                "amount": str(order.amount),
                "status": order.status,
                "pix": pix_payload(),
                "email_delivery_ready": email_delivery_ready(),
                "message": "Faça o Pix e envie o comprovante para a administração. Após a conferência, você receberá sua chave de ativação.",
            },
            status=status.HTTP_201_CREATED,
        )


class OwnerLicenseActivationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, slug):
        member = owner_membership(request, slug)
        code = str(request.data.get("license_key", ""))
        if not code:
            raise ValidationError({"license_key": "Informe a chave de ativação."})
        with transaction.atomic():
            key = LicenseKey.objects.select_for_update().select_related("plan").filter(
                key_digest__in={hash_license_key(code), legacy_hash_license_key(code)},
                is_active=True,
                activated_by__isnull=True,
            ).first()
            if not key or (key.assigned_to_id and key.assigned_to_id != member.barbershop_id):
                raise AuthenticationFailed("Chave inválida, já utilizada ou vinculada a outra barbearia.")
            now = timezone.now()
            current = ShopSubscription.objects.select_for_update().filter(
                barbershop=member.barbershop
            ).first()
            starts_at = now
            if current and current.ends_at > now:
                starts_at = current.ends_at
            ends_at = starts_at + timedelta(days=key.plan.duration_days)
            if current:
                current.plan = key.plan
                current.source = ShopSubscription.Source.LICENSE
                current.starts_at = starts_at
                current.ends_at = ends_at
                current.save(update_fields=["plan", "source", "starts_at", "ends_at", "updated_at"])
            else:
                current = ShopSubscription.objects.create(
                    barbershop=member.barbershop,
                    plan=key.plan,
                    source=ShopSubscription.Source.LICENSE,
                    starts_at=starts_at,
                    ends_at=ends_at,
                )
            key.activated_by = member.barbershop
            key.activated_at = now
            key.is_active = False
            key.save(update_fields=["activated_by", "activated_at", "is_active"])
            record_audit(
                "subscription.license.activated",
                request=request,
                barbershop=member.barbershop,
                details={"plan_code": key.plan.code, "license_hint": key.key_hint},
            )
        return Response({"subscription": subscription_payload(member.barbershop), "message": "Plano ativado com sucesso."})


class PlatformAdminMixin:
    permission_classes = [IsAuthenticated]

    def check_admin(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied("Acesso exclusivo à administração da plataforma.")


class PlatformPlansView(PlatformAdminMixin, APIView):
    def get(self, request):
        self.check_admin(request)
        current_codes = [
            SubscriptionPlan.Code.TRIAL_7,
            SubscriptionPlan.Code.STARTER,
            SubscriptionPlan.Code.PRO,
            SubscriptionPlan.Code.MASTER,
        ]
        return Response([
            plan_payload(plan)
            for plan in SubscriptionPlan.objects.filter(code__in=current_codes)
        ])


class PlatformPlanDetailView(PlatformAdminMixin, APIView):
    def patch(self, request, plan_id):
        self.check_admin(request)
        plan = get_object_or_404(SubscriptionPlan, pk=plan_id, is_trial=False)
        try:
            price = Decimal(str(request.data.get("price")))
        except (InvalidOperation, TypeError, ValueError) as error:
            raise ValidationError({"price": "Informe um valor válido."}) from error
        if price < 0 or price > Decimal("999999.99"):
            raise ValidationError({"price": "O preço não pode ser negativo."})
        plan.price = price
        if "is_active" in request.data:
            plan.is_active = bool(request.data.get("is_active")) and price > 0
        elif price > 0:
            plan.is_active = True
        else:
            plan.is_active = False
        plan.save(update_fields=["price", "is_active"])
        record_audit(
            "platform.plan.changed",
            request=request,
            details={"plan_code": plan.code, "price": str(plan.price), "is_active": plan.is_active},
        )
        return Response(plan_payload(plan))


class PlatformBillingSettingsView(PlatformAdminMixin, APIView):
    def get(self, request):
        self.check_admin(request)
        settings, _ = PlatformBillingSettings.objects.get_or_create(pk=1)
        return Response(platform_billing_payload())

    def patch(self, request):
        self.check_admin(request)
        settings, _ = PlatformBillingSettings.objects.get_or_create(pk=1)
        for field in ("pix_key", "pix_recipient", "pix_city"):
            if field in request.data:
                setattr(settings, field, str(request.data[field]).strip()[:180])
        settings.save()
        return Response(platform_billing_payload())


class PlatformOrdersView(PlatformAdminMixin, APIView):
    def get(self, request):
        self.check_admin(request)
        orders = SubscriptionOrder.objects.select_related("barbershop", "plan").all()[:100]
        return Response(
            [
                {
                    "id": order.pk,
                    "shop": order.barbershop.name,
                    "slug": order.barbershop.slug,
                    "plan": order.plan.name,
                    "amount": str(order.amount),
                    "status": order.status,
                    "status_display": order.get_status_display(),
                    "created_at": order.created_at,
                    "email_sent_at": order.email_sent_at,
                    "email_delivery_error": order.email_delivery_error,
                }
                for order in orders
            ]
        )


class PlatformOrderApproveView(PlatformAdminMixin, APIView):
    def post(self, request, order_id):
        self.check_admin(request)
        with transaction.atomic():
            order = get_object_or_404(
                SubscriptionOrder.objects.select_for_update().select_related("plan", "barbershop"),
                pk=order_id,
            )
            if order.status != SubscriptionOrder.Status.PENDING:
                raise ValidationError({"detail": "Este pedido já foi processado."})
            owner = order.barbershop.memberships.select_related("user").filter(
                role=Membership.Role.OWNER, is_active=True
            ).first()
            if not owner or not owner.user.email:
                raise ValidationError({"detail": "Informe um e-mail valido para o responsavel antes de liberar a chave."})
            try:
                validate_email(owner.user.email)
            except DjangoValidationError as error:
                raise ValidationError({"detail": "O e-mail do responsavel e invalido."}) from error
            code = issue_license_key(order.plan, assigned_to=order.barbershop, order=order)
            order.status = SubscriptionOrder.Status.PAID
            order.paid_at = timezone.now()
            order.save(update_fields=["status", "paid_at"])
            record_audit(
                "billing.manual_order.approved",
                request=request,
                barbershop=order.barbershop,
                details={"order_id": order.pk, "plan_code": order.plan.code, "amount": str(order.amount)},
            )
        email_sent, email_mode, email_error = send_activation_email(order, owner, code)
        order.email_sent_at = timezone.now() if email_sent else None
        order.email_delivery_error = email_error
        order.save(update_fields=["email_sent_at", "email_delivery_error"])
        return Response({
            "license_key": code,
            "shop": order.barbershop.name,
            "plan": order.plan.name,
            "email": owner.user.email,
            "email_sent": email_sent,
            "email_mode": email_mode,
            "email_error": email_error,
        })


class PlatformOrderResendView(PlatformAdminMixin, APIView):
    def post(self, request, order_id):
        self.check_admin(request)
        with transaction.atomic():
            order = get_object_or_404(
                SubscriptionOrder.objects.select_for_update().select_related("plan", "barbershop"),
                pk=order_id,
            )
            if order.status != SubscriptionOrder.Status.PAID:
                raise ValidationError({"detail": "Confirme o pagamento antes de reenviar a chave."})
            owner = order.barbershop.memberships.select_related("user").filter(
                role=Membership.Role.OWNER, is_active=True
            ).first()
            if not owner or not owner.user.email:
                raise ValidationError({"detail": "Cadastre um e-mail valido para o responsavel."})
            try:
                validate_email(owner.user.email)
            except DjangoValidationError as error:
                raise ValidationError({"detail": "O e-mail do responsavel e invalido."}) from error
            previous_key = LicenseKey.objects.select_for_update().filter(order=order).first()
            if previous_key and previous_key.activated_by_id:
                raise ValidationError({"detail": "Esta chave ja foi ativada. O plano ja esta liberado."})
            if previous_key:
                previous_key.is_active = False
                previous_key.order = None
                previous_key.save(update_fields=["is_active", "order"])
            code = issue_license_key(order.plan, assigned_to=order.barbershop, order=order)
            record_audit(
                "billing.license.resent",
                request=request,
                barbershop=order.barbershop,
                details={"order_id": order.pk, "plan_code": order.plan.code},
            )

        email_sent, email_mode, email_error = send_activation_email(order, owner, code)
        order.email_sent_at = timezone.now() if email_sent else None
        order.email_delivery_error = email_error
        order.save(update_fields=["email_sent_at", "email_delivery_error"])
        return Response({
            "license_key": code,
            "shop": order.barbershop.name,
            "plan": order.plan.name,
            "email": owner.user.email,
            "email_sent": email_sent,
            "email_mode": email_mode,
            "email_error": email_error,
        })


class PlatformLicenseKeysView(PlatformAdminMixin, APIView):
    def post(self, request):
        self.check_admin(request)
        plan = get_object_or_404(
            SubscriptionPlan.objects.filter(is_active=True, is_trial=False),
            code=str(request.data.get("plan_code", "")),
        )
        if plan.price <= 0:
            raise ValidationError({"plan_code": "Defina um preço antes de gerar chaves."})
        code = issue_license_key(plan)
        return Response({"license_key": code, "plan": plan.name}, status=status.HTTP_201_CREATED)

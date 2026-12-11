import base64
import hashlib
import json
import logging
import uuid
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from appointments.audit import record_audit
from appointments.models import Barbershop, LicenseKey, SubscriptionOrder

from .models import PixCharge, PixWebhookEvent
from .providers import mercadopago


logger = logging.getLogger("billing.pix")


def qr_code_data_url(payload):
    import qrcode
    from qrcode.image.svg import SvgPathImage

    qr = qrcode.QRCode(box_size=6, border=2)
    qr.add_data(payload)
    qr.make(fit=True)
    image = qr.make_image(image_factory=SvgPathImage)
    output = BytesIO()
    image.save(output)
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def charge_qr_data_url(charge):
    encoded = (charge.qr_code_base64 or "").strip()
    if encoded:
        if encoded.startswith("data:image/"):
            return encoded
        return f"data:image/png;base64,{encoded}"
    if charge.pix_copy_paste:
        return qr_code_data_url(charge.pix_copy_paste)
    return ""


def charge_payload(charge):
    qr_code = charge_qr_data_url(charge)
    return {
        "id": charge.order_id,
        "plan": charge.order.plan.name,
        "amount": str(charge.amount),
        "status": charge.status,
        "pix": {
            "pix_copia_e_cola": charge.pix_copy_paste,
            "qr_code_data_url": qr_code,
        },
        "pix_copia_e_cola": charge.pix_copy_paste,
        "qr_code_data_url": qr_code,
        "expires_at": charge.expires_at,
        "message": "Escaneie o QR Code ou copie o código Pix. A confirmação ocorre automaticamente.",
    }


def create_pix_charge(order, payer_email, request=None):
    if not mercadopago.is_configured():
        raise mercadopago.MercadoPagoApiError("MERCADOPAGO_ACCESS_TOKEN não está configurado.")
    if not payer_email:
        raise mercadopago.MercadoPagoApiError("Informe o e-mail do responsável para gerar o Pix.")

    charge, _ = PixCharge.objects.get_or_create(
        order=order,
        defaults={
            "txid": f"MDM{uuid.uuid4().hex}",
            "amount": order.amount,
            "pix_copy_paste": "",
        },
    )
    if charge.amount != order.amount:
        raise mercadopago.MercadoPagoApiError("O valor da cobrança não corresponde ao pedido.")
    if charge.provider_payment_id and charge.pix_copy_paste and charge.qr_code_base64:
        return charge
    needs_audit_event = not charge.provider_payment_id

    response = mercadopago.create_pix_payment(
        amount=order.amount,
        description=f"Plano {order.plan.name} - {order.barbershop.name}",
        payer_email=payer_email,
        external_reference=order.pk,
        idempotency_key=charge.idempotency_key,
    )
    payment_id = str(response.get("id", "")).strip()
    transaction_data = (response.get("point_of_interaction") or {}).get("transaction_data") or {}
    qr_code = str(transaction_data.get("qr_code", "")).strip()
    qr_code_base64 = str(transaction_data.get("qr_code_base64", "")).strip()
    if not payment_id or not qr_code or not qr_code_base64:
        raise mercadopago.MercadoPagoApiError(
            "A API do Mercado Pago não retornou o ID e os dados completos do Pix."
        )
    if qr_code_base64.startswith("data:image/"):
        qr_code_base64 = qr_code_base64.partition("base64,")[2]

    try:
        returned_expiration = parse_datetime(str(response.get("date_of_expiration", "")))
    except ValueError:
        returned_expiration = None
    charge.provider_payment_id = payment_id
    charge.pix_copy_paste = qr_code
    charge.qr_code_base64 = qr_code_base64
    charge.expires_at = returned_expiration
    charge.save(
        update_fields=[
            "provider_payment_id",
            "pix_copy_paste",
            "qr_code_base64",
            "expires_at",
            "updated_at",
        ]
    )
    if needs_audit_event:
        record_audit(
            "billing.pix.charge_created",
            request=request,
            barbershop=order.barbershop,
            details={
                "order_id": order.pk,
                "plan_code": order.plan.code,
                "amount": str(order.amount),
                "provider_payment_id": payment_id,
            },
        )
    return charge


def _payment_reference_data(payment_id, payment):
    returned_id = str(payment.get("id", "")).strip()
    if returned_id != payment_id:
        raise ValueError("O ID retornado pelo Mercado Pago não corresponde à notificação.")

    external_reference = str(payment.get("external_reference", "")).strip()
    if not external_reference.isdigit():
        raise ValueError("O pagamento não está vinculado a um pedido válido.")
    charge = (
        PixCharge.objects.select_related("order__plan", "order__barbershop")
        .filter(order_id=int(external_reference))
        .first()
    )
    if not charge or charge.provider_payment_id != payment_id:
        raise ValueError("Não existe uma cobrança correspondente a este pagamento.")

    if payment.get("payment_method_id") != "pix":
        raise ValueError("O pagamento informado não foi feito por Pix.")
    currency = payment.get("currency_id")
    if currency and currency != "BRL":
        raise ValueError("A moeda do pagamento não é BRL.")
    try:
        amount = Decimal(str(payment.get("transaction_amount", ""))).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError):
        raise ValueError("O Mercado Pago retornou um valor inválido.") from None
    if amount != charge.amount:
        raise ValueError("O valor confirmado não corresponde ao valor do pedido.")
    return charge, amount


def process_mercadopago_webhook(payload, payment_id=None):
    if not isinstance(payload, dict):
        raise ValueError("O corpo do webhook deve ser um objeto JSON.")
    notification_type = str(payload.get("type") or payload.get("topic") or "").lower()
    if notification_type and notification_type != "payment":
        return {"ignored": True, "type": notification_type}

    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    payment_id = str(payment_id or data.get("id") or payload.get("id") or "").strip()
    if not payment_id:
        raise ValueError("O webhook não informou o ID do pagamento.")

    payment = mercadopago.get_payment(payment_id)
    charge, amount = _payment_reference_data(payment_id, payment)
    if payment.get("status") != "approved":
        return {
            "payment_id": payment_id,
            "status": str(payment.get("status", "unknown")),
            "duplicate": False,
        }

    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()
    now = timezone.now()
    with transaction.atomic():
        Barbershop.objects.select_for_update().get(pk=charge.order.barbershop_id)
        charge = (
            PixCharge.objects.select_for_update()
            .select_related("order__plan", "order__barbershop")
            .get(pk=charge.pk)
        )
        order = SubscriptionOrder.objects.select_for_update().get(pk=charge.order_id)
        previous = PixWebhookEvent.objects.filter(payment_id=payment_id).first()
        if previous:
            if previous.charge_id != charge.pk:
                raise ValueError("O ID de pagamento já está associado a outra cobrança.")
            return {"payment_id": payment_id, "duplicate": True}

        if order.status == SubscriptionOrder.Status.PAID or charge.status == PixCharge.Status.PAID:
            PixWebhookEvent.objects.create(
                charge=charge,
                txid=charge.txid,
                payment_id=payment_id,
                payload_digest=digest,
            )
            return {"payment_id": payment_id, "duplicate": True}
        if order.status != SubscriptionOrder.Status.PENDING:
            raise ValueError("O pedido não está aguardando pagamento.")

        PixWebhookEvent.objects.create(
            charge=charge,
            txid=charge.txid,
            payment_id=payment_id,
            payload_digest=digest,
        )
        charge.status = PixCharge.Status.PAID
        charge.paid_at = now
        charge.save(update_fields=["status", "paid_at", "updated_at"])
        order.status = SubscriptionOrder.Status.PAID
        order.paid_at = now
        order.save(update_fields=["status", "paid_at"])

        activation_code = None
        if not LicenseKey.objects.filter(order=order).exists():
            from appointments.subscription_views import issue_license_key

            activation_code = issue_license_key(
                order.plan,
                assigned_to=order.barbershop,
                order=order,
            )
        record_audit(
            "billing.pix.payment_confirmed",
            barbershop=order.barbershop,
            details={
                "order_id": order.pk,
                "plan_code": order.plan.code,
                "amount": str(amount),
                "provider_payment_id": payment_id,
            },
        )
        if activation_code:
            transaction.on_commit(
                lambda order_id=order.pk, code=activation_code: _deliver_activation_key(order_id, code)
            )
    return {"payment_id": payment_id, "duplicate": False}


def _deliver_activation_key(order_id, code):
    try:
        order = SubscriptionOrder.objects.select_related("plan", "barbershop").get(pk=order_id)
        owner = order.barbershop.memberships.select_related("user").filter(role="owner", is_active=True).first()
        if not owner or not owner.user.email:
            order.email_sent_at = None
            order.email_delivery_error = "Cadastre um e-mail para o responsável da barbearia."
            order.save(update_fields=["email_sent_at", "email_delivery_error"])
            return
        from appointments.subscription_views import send_activation_email

        email_sent, _email_mode, email_error = send_activation_email(order, owner, code)
        order.email_sent_at = timezone.now() if email_sent else None
        order.email_delivery_error = email_error
        order.save(update_fields=["email_sent_at", "email_delivery_error"])
    except Exception:
        logger.exception("Falha ao enviar chave de ativação do pedido order_id=%s", order_id)

import base64
import hashlib
import logging
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.db import transaction
from django.utils import timezone

from appointments.audit import record_audit
from appointments.models import Barbershop, ShopSubscription, SubscriptionOrder

from .models import PixCharge, PixWebhookEvent
from .providers import banco_inter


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


def charge_payload(charge):
    qr_code = qr_code_data_url(charge.pix_copy_paste)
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


def create_pix_charge(order, request=None):
    txid = f"MDM{uuid.uuid4().hex}"  # 35 alphanumeric characters, within Pix's 26-35 limit.
    charge = PixCharge.objects.create(order=order, txid=txid, amount=order.amount, pix_copy_paste="")
    try:
        response = banco_inter.create_immediate_charge(
            txid,
            order.amount,
            f"Plano {order.plan.name} - {order.barbershop.name}",
        )
    except banco_inter.InterApiError:
        charge.delete()
        raise
    charge.pix_copy_paste = response["pixCopiaECola"]
    creation = response.get("calendario", {}).get("criacao")
    if creation:
        try:
            from django.utils.dateparse import parse_datetime

            created_at = parse_datetime(creation)
            if created_at:
                seconds = int(response.get("calendario", {}).get("expiracao", 3600))
                charge.expires_at = created_at + timedelta(seconds=seconds)
        except (TypeError, ValueError):
            logger.info("Resposta Inter sem calendário de expiração utilizável; txid=%s", txid)
    charge.save(update_fields=["pix_copy_paste", "expires_at", "updated_at"])
    record_audit(
        "billing.pix.charge_created",
        request=request,
        barbershop=order.barbershop,
        details={"order_id": order.pk, "plan_code": order.plan.code, "amount": str(order.amount), "txid": txid},
    )
    return charge


def _verified_inter_payment(txid, end_to_end_id, amount):
    remote_charge = banco_inter.get_immediate_charge(txid)
    if remote_charge.get("status") != "CONCLUIDA":
        return False
    remote_payments = remote_charge.get("pix") or []
    for payment in remote_payments:
        try:
            remote_amount = Decimal(str(payment.get("valor", "")))
        except (InvalidOperation, TypeError):
            continue
        if payment.get("endToEndId") == end_to_end_id and remote_amount == amount:
            return True
    return False


class PaymentNotConfirmed(ValueError):
    """The Inter API has not confirmed a callback yet; ask it to retry."""


def process_pix_webhook(payload):
    payments = payload.get("pix") if isinstance(payload, dict) else None
    if not isinstance(payments, list) or not payments:
        raise ValueError("O webhook deve conter uma lista pix.")
    results = []
    for payment in payments:
        if not isinstance(payment, dict):
            raise ValueError("O item de pagamento Pix é inválido.")
        txid = str(payment.get("txid", ""))
        end_to_end_id = str(payment.get("endToEndId", ""))
        try:
            amount = Decimal(str(payment.get("valor", ""))).quantize(Decimal("0.01"))
        except (InvalidOperation, TypeError):
            raise ValueError("O valor informado pelo webhook é inválido.")
        if not txid or not end_to_end_id or amount <= 0:
            raise ValueError("O webhook precisa informar txid, endToEndId e valor positivo.")

        previous = PixWebhookEvent.objects.filter(end_to_end_id=end_to_end_id).select_related("charge").first()
        charge = PixCharge.objects.select_related("order__plan", "order__barbershop").filter(txid=txid).first()
        if not charge or charge.amount != amount:
            raise ValueError("Cobrança inexistente ou valor divergente.")
        if previous:
            if previous.charge_id != charge.pk:
                raise ValueError("O endToEndId já está associado a outra cobrança.")
            results.append({"txid": txid, "duplicate": True})
            continue
        if not _verified_inter_payment(txid, end_to_end_id, amount):
            logger.warning("Webhook Pix não validado no Inter; txid=%s", txid)
            raise PaymentNotConfirmed("O Inter ainda não confirma esse pagamento.")

        digest = hashlib.sha256(repr(sorted(payment.items())).encode("utf-8")).hexdigest()
        with transaction.atomic():
            Barbershop.objects.select_for_update().get(pk=charge.order.barbershop_id)
            charge = PixCharge.objects.select_for_update().select_related("order__plan", "order__barbershop").get(pk=charge.pk)
            duplicate = PixWebhookEvent.objects.filter(end_to_end_id=end_to_end_id).first()
            if duplicate:
                if duplicate.charge_id != charge.pk:
                    raise ValueError("O endToEndId já está associado a outra cobrança.")
                results.append({"txid": txid, "duplicate": True})
                continue
            if charge.status == PixCharge.Status.PAID:
                raise ValueError("Esta cobrança já foi liquidada por outro pagamento.")
            PixWebhookEvent.objects.create(
                charge=charge,
                txid=txid,
                end_to_end_id=end_to_end_id,
                payload_digest=digest,
            )
            now = timezone.now()
            charge.status = PixCharge.Status.PAID
            charge.end_to_end_id = end_to_end_id
            charge.paid_at = now
            charge.save(update_fields=["status", "end_to_end_id", "paid_at", "updated_at"])
            order = SubscriptionOrder.objects.select_for_update().get(pk=charge.order_id)
            if order.status != SubscriptionOrder.Status.PAID:
                order.status = SubscriptionOrder.Status.PAID
                order.paid_at = now
                order.save(update_fields=["status", "paid_at"])
            subscription, created = ShopSubscription.objects.select_for_update().get_or_create(
                barbershop=order.barbershop,
                defaults={
                    "plan": order.plan,
                    "source": ShopSubscription.Source.PIX,
                    "starts_at": now,
                    "ends_at": now + timedelta(days=order.plan.duration_days),
                },
            )
            if not created:
                starts_at = subscription.ends_at if subscription.ends_at > now else now
                subscription.plan = order.plan
                subscription.source = ShopSubscription.Source.PIX
                subscription.starts_at = starts_at
                subscription.ends_at = starts_at + timedelta(days=order.plan.duration_days)
                subscription.save(update_fields=["plan", "source", "starts_at", "ends_at", "updated_at"])
            record_audit(
                "billing.pix.payment_confirmed",
                barbershop=order.barbershop,
                details={"order_id": order.pk, "plan_code": order.plan.code, "amount": str(amount), "txid": txid, "end_to_end_id": end_to_end_id},
            )
            transaction.on_commit(lambda order_id=order.pk: _queue_receipt(order_id))
        results.append({"txid": txid, "duplicate": False})
    return results


def _queue_receipt(order_id):
    try:
        order = SubscriptionOrder.objects.select_related("barbershop").get(pk=order_id)
        owner = order.barbershop.memberships.select_related("user").filter(role="owner", is_active=True).first()
        if owner and owner.user.email:
            from notifications.services import enqueue_notification

            enqueue_notification(
                channel="email",
                recipient=owner.user.email,
                template="pix_receipt",
                payload={"shop_name": order.barbershop.name, "plan_name": order.plan.name, "amount": str(order.amount)},
                barbershop=order.barbershop,
                idempotency_key=f"pix-receipt:{order.pk}",
            )
    except Exception:
        logger.exception("Falha ao enfileirar recibo de pagamento order_id=%s", order_id)

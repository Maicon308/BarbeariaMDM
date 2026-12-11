import logging

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from appointments.subscription_views import owner_membership, subscription_payload

from .models import PixCharge
from .providers import mercadopago
from .security import verify_mercadopago_signature
from .services import charge_payload, create_pix_charge, process_mercadopago_webhook


logger = logging.getLogger("billing.webhook")


class PixChargeCreateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "pix_charge"

    def post(self, request, slug):
        """Compatibility endpoint for owners who initiate a charge directly."""
        member = owner_membership(request, slug)
        from appointments.models import SubscriptionOrder, SubscriptionPlan

        plan = SubscriptionPlan.objects.filter(
            code=str(request.data.get("plan_code", "")),
            is_active=True,
            is_trial=False,
            price__gt=0,
        ).first()
        if plan is None:
            raise ValidationError({"plan_code": "Escolha um plano disponível."})
        order = SubscriptionOrder.objects.create(
            barbershop=member.barbershop,
            plan=plan,
            amount=plan.price,
        )
        try:
            charge = create_pix_charge(order, member.user.email, request=request)
        except mercadopago.MercadoPagoApiError as error:
            logger.exception("Não foi possível criar cobrança Pix order_id=%s", order.pk)
            return Response({"detail": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(charge_payload(charge), status=status.HTTP_201_CREATED)


class PixChargeStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, slug, order_id):
        member = owner_membership(request, slug)
        charge = PixCharge.objects.select_related("order__plan", "order__barbershop").filter(
            order_id=order_id,
            order__barbershop=member.barbershop,
        ).first()
        if charge is None:
            return Response({"detail": "Cobrança Pix não encontrada."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "status": charge.status,
                "paid_at": charge.paid_at,
                "expires_at": charge.expires_at,
                "order_status": charge.order.status,
                "email_sent_at": charge.order.email_sent_at,
                "email_delivery_error": charge.order.email_delivery_error,
                "subscription": subscription_payload(member.barbershop),
            }
        )


class MercadoPagoWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "pix_webhook"

    def post(self, request):
        payload = request.data if isinstance(request.data, dict) else {}
        notification_type = str(
            payload.get("type")
            or payload.get("topic")
            or request.query_params.get("type")
            or request.query_params.get("topic")
            or ""
        ).lower()
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        signed_data_id = (
            request.query_params.get("data.id")
            or request.query_params.get("data_id")
            or data.get("id")
        )
        if not verify_mercadopago_signature(
            request.headers.get("x-signature", ""),
            request.headers.get("x-request-id", ""),
            str(signed_data_id or ""),
            settings.MERCADOPAGO_WEBHOOK_SECRET,
        ):
            logger.warning("Webhook do Mercado Pago recusado: assinatura inválida")
            return Response(
                {"detail": "Assinatura do webhook inválida."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if notification_type and notification_type != "payment":
            return Response({"ignored": True, "type": notification_type}, status=status.HTTP_200_OK)

        payment_id = (
            request.query_params.get("data.id")
            or request.query_params.get("data_id")
            or data.get("id")
            or request.query_params.get("id")
        )
        try:
            result = process_mercadopago_webhook(payload, payment_id=payment_id)
        except mercadopago.MercadoPagoApiError as error:
            logger.warning("Webhook aguarda validação autenticada no Mercado Pago: %s", error)
            return Response({"detail": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except ValueError as error:
            logger.warning("Webhook do Mercado Pago recusado: %s", error)
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"received": 1, "payment": result}, status=status.HTTP_200_OK)

import hashlib
import hmac
import uuid
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from appointments.models import (
    Barbershop,
    LicenseKey,
    Membership,
    ShopSubscription,
    SubscriptionOrder,
    SubscriptionPlan,
)

from .models import PixCharge, PixWebhookEvent
from .providers import mercadopago
from .services import charge_payload, create_pix_charge


class MercadoPagoProviderTests(TestCase):
    @override_settings(
        MERCADOPAGO_ACCESS_TOKEN="APP_USR-test-token",
        MERCADOPAGO_WEBHOOK_URL="https://example.test/api/v1/webhooks/mercadopago/",
    )
    @patch("billing.providers.mercadopago.requests.request")
    def test_pix_payment_uses_bearer_idempotency_and_https_notification(self, request_mock):
        response = Mock(ok=True, status_code=201, content=b"{}")
        response.json.return_value = {"id": 123, "status": "pending"}
        request_mock.return_value = response
        idempotency_key = str(uuid.uuid4())

        result = mercadopago.create_pix_payment(
            amount=Decimal("89.90"),
            description="Plano Pro - Barbearia Central",
            payer_email="dono@example.com",
            external_reference=42,
            idempotency_key=idempotency_key,
        )

        request_mock.assert_called_once()
        method, url = request_mock.call_args.args[:2]
        options = request_mock.call_args.kwargs
        self.assertEqual((method, url), ("POST", "https://api.mercadopago.com/v1/payments"))
        self.assertEqual(options["headers"]["Authorization"], "Bearer APP_USR-test-token")
        self.assertEqual(options["headers"]["Content-Type"], "application/json")
        self.assertEqual(options["headers"]["X-Idempotency-Key"], idempotency_key)
        self.assertEqual(options["json"]["transaction_amount"], 89.9)
        self.assertEqual(options["json"]["description"], "Plano Pro - Barbearia Central")
        self.assertEqual(options["json"]["payment_method_id"], "pix")
        self.assertEqual(options["json"]["payer"], {"email": "dono@example.com"})
        self.assertEqual(options["json"]["external_reference"], "42")
        self.assertEqual(
            options["json"]["notification_url"],
            "https://example.test/api/v1/webhooks/mercadopago/",
        )
        self.assertEqual(result["id"], 123)

    @override_settings(
        MERCADOPAGO_ACCESS_TOKEN="APP_USR-test-token",
        MERCADOPAGO_WEBHOOK_URL="http://localhost:8000/api/v1/webhooks/mercadopago/",
    )
    @patch("billing.providers.mercadopago.requests.request")
    def test_non_https_notification_url_is_not_sent(self, request_mock):
        response = Mock(ok=True, status_code=201, content=b"{}")
        response.json.return_value = {"id": 123}
        request_mock.return_value = response

        mercadopago.create_pix_payment(
            amount=Decimal("1.00"),
            description="Teste",
            payer_email="dono@example.com",
            external_reference=42,
            idempotency_key=str(uuid.uuid4()),
        )

        self.assertNotIn("notification_url", request_mock.call_args.kwargs["json"])

    @override_settings(MERCADOPAGO_ACCESS_TOKEN="APP_USR-test-token")
    @patch("billing.providers.mercadopago.requests.request")
    def test_payment_lookup_uses_authorized_payments_api(self, request_mock):
        response = Mock(ok=True, status_code=200, content=b"{}")
        response.json.return_value = {"id": 123, "status": "approved"}
        request_mock.return_value = response

        payment = mercadopago.get_payment("123")

        request_mock.assert_called_once_with(
            "GET",
            "https://api.mercadopago.com/v1/payments/123",
            headers={
                "Authorization": "Bearer APP_USR-test-token",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=None,
            timeout=(5, 20),
        )
        self.assertEqual(payment["status"], "approved")


class MercadoPagoDiagnosticCommandTests(SimpleTestCase):
    @override_settings(MERCADOPAGO_ACCESS_TOKEN="APP_USR-test-token")
    @patch(
        "billing.management.commands.testar_pix_mp.mercadopago.create_pix_payment",
        return_value={
            "id": 123456,
            "point_of_interaction": {
                "transaction_data": {"qr_code": "123456789012345678901234-rest"}
            },
        },
    )
    def test_command_creates_a_diagnostic_payment_without_exposing_full_qr(self, create_payment):
        output = StringIO()

        call_command("testar_pix_mp", "1.00", "dono@example.com", stdout=output)

        self.assertEqual(create_payment.call_args.kwargs["amount"], Decimal("1.00"))
        self.assertEqual(create_payment.call_args.kwargs["payer_email"], "dono@example.com")
        self.assertIn("ID do pagamento: 123456", output.getvalue())
        self.assertIn("123456789012345678901234...", output.getvalue())
        self.assertNotIn("123456789012345678901234-rest", output.getvalue())

    @override_settings(MERCADOPAGO_ACCESS_TOKEN="")
    def test_command_requires_a_configured_access_token(self):
        with self.assertRaisesMessage(CommandError, "Defina MERCADOPAGO_ACCESS_TOKEN"):
            call_command("testar_pix_mp", "1.00", "dono@example.com", stdout=StringIO())


class PixChargeCreationTests(TestCase):
    def setUp(self):
        self.shop = Barbershop.objects.create(name="Barbearia Pix", slug="barbearia-charge")
        self.plan = SubscriptionPlan.objects.get(code=SubscriptionPlan.Code.PRO)
        self.order = SubscriptionOrder.objects.create(
            barbershop=self.shop,
            plan=self.plan,
            amount=Decimal("89.90"),
        )

    @override_settings(MERCADOPAGO_ACCESS_TOKEN="APP_USR-test-token")
    @patch("billing.providers.mercadopago.create_pix_payment")
    def test_charge_persists_payment_id_copy_paste_and_qr_from_mercado_pago(self, create_payment):
        create_payment.return_value = {
            "id": 987654321,
            "status": "pending",
            "date_of_expiration": "2026-12-11T12:00:00.000-03:00",
            "point_of_interaction": {
                "transaction_data": {
                    "qr_code": "000201copy-and-paste",
                    "qr_code_base64": "aW1hZ2UtZGF0YQ==",
                }
            },
        }

        charge = create_pix_charge(self.order, "dono@example.com")

        self.assertEqual(charge.provider_payment_id, "987654321")
        self.assertEqual(charge.pix_copy_paste, "000201copy-and-paste")
        self.assertEqual(charge.qr_code_base64, "aW1hZ2UtZGF0YQ==")
        self.assertEqual(charge_payload(charge)["pix"]["qr_code_data_url"], "data:image/png;base64,aW1hZ2UtZGF0YQ==")
        self.assertEqual(create_payment.call_args.kwargs["external_reference"], self.order.pk)
        self.assertEqual(create_payment.call_args.kwargs["payer_email"], "dono@example.com")
        self.assertEqual(create_payment.call_args.kwargs["idempotency_key"], charge.idempotency_key)

        retry = create_pix_charge(self.order, "dono@example.com")
        self.assertEqual(retry.pk, charge.pk)
        create_payment.assert_called_once()


class MercadoPagoWebhookTests(TestCase):
    SECRET = "webhook-test-secret"
    REQUEST_ID = "request-id-123"
    PAYMENT_ID = "987654321"

    def setUp(self):
        self.client = APIClient()
        self.shop = Barbershop.objects.create(name="Barbearia Pix", slug="barbearia-pix")
        self.owner = get_user_model().objects.create_user(
            username="owner-pix",
            email="owner@example.com",
            password="unused-in-test",
        )
        Membership.objects.create(
            barbershop=self.shop,
            user=self.owner,
            role=Membership.Role.OWNER,
        )
        self.plan = SubscriptionPlan.objects.get(code=SubscriptionPlan.Code.PRO)
        self.now = timezone.now()
        self.subscription = ShopSubscription.objects.create(
            barbershop=self.shop,
            plan=SubscriptionPlan.objects.get(code=SubscriptionPlan.Code.TRIAL_7),
            source=ShopSubscription.Source.TRIAL,
            starts_at=self.now - timedelta(days=3),
            ends_at=self.now + timedelta(days=4),
        )
        self.order = SubscriptionOrder.objects.create(
            barbershop=self.shop,
            plan=self.plan,
            amount=Decimal("89.90"),
        )
        self.charge = PixCharge.objects.create(
            order=self.order,
            txid="MDM" + "b" * 32,
            provider_payment_id=self.PAYMENT_ID,
            amount=Decimal("89.90"),
            pix_copy_paste="000201pix",
            qr_code_base64="aW1hZ2U=",
        )
        self.payload = {
            "action": "payment.updated",
            "api_version": "v1",
            "data": {"id": self.PAYMENT_ID},
            "type": "payment",
        }
        self.approved_payment = {
            "id": int(self.PAYMENT_ID),
            "status": "approved",
            "external_reference": str(self.order.pk),
            "payment_method_id": "pix",
            "currency_id": "BRL",
            "transaction_amount": 89.90,
        }

    def signature(self, payment_id=None):
        timestamp = "1704908010"
        manifest = f"id:{payment_id or self.PAYMENT_ID};request-id:{self.REQUEST_ID};ts:{timestamp};"
        digest = hmac.new(self.SECRET.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        return f"ts={timestamp},v1={digest}"

    def post_webhook(self, signature=None):
        return self.client.post(
            f"{reverse('mercadopago-webhook')}?data.id={self.PAYMENT_ID}",
            self.payload,
            format="json",
            HTTP_X_SIGNATURE=signature or self.signature(),
            HTTP_X_REQUEST_ID=self.REQUEST_ID,
        )

    @override_settings(
        MERCADOPAGO_WEBHOOK_SECRET=SECRET,
        MERCADOPAGO_ACCESS_TOKEN="APP_USR-test-token",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="billing@example.com",
    )
    @patch("billing.providers.mercadopago.get_payment")
    def test_approved_webhook_checks_mercado_pago_and_delivers_one_activation_email(self, get_payment):
        get_payment.return_value = self.approved_payment
        original_expiry = self.subscription.ends_at

        with self.captureOnCommitCallbacks(execute=True):
            first = self.post_webhook()
            second = self.post_webhook()

        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data["payment"]["duplicate"], False)
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data["payment"]["duplicate"], True)
        self.assertEqual(get_payment.call_count, 2)
        self.assertEqual(
            SubscriptionOrder.objects.get(pk=self.order.pk).status,
            SubscriptionOrder.Status.PAID,
        )
        self.assertEqual(PixCharge.objects.get(pk=self.charge.pk).status, PixCharge.Status.PAID)
        self.assertEqual(PixWebhookEvent.objects.filter(payment_id=self.PAYMENT_ID).count(), 1)
        self.assertEqual(LicenseKey.objects.filter(order=self.order, is_active=True).count(), 1)
        self.assertIsNotNone(SubscriptionOrder.objects.get(pk=self.order.pk).email_sent_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Sua chave de ativacao unica e:", mail.outbox[0].body)
        self.assertEqual(ShopSubscription.objects.get(pk=self.subscription.pk).ends_at, original_expiry)

        activation_code = mail.outbox[0].body.split("Sua chave de ativacao unica e:\n", 1)[1].split("\n", 1)[0]
        self.client.force_authenticate(user=self.owner)
        activation = self.client.post(
            reverse("shop-license-activate", args=[self.shop.slug]),
            {"license_key": activation_code},
            format="json",
        )
        self.assertEqual(activation.status_code, 200, activation.data)
        self.assertEqual(
            ShopSubscription.objects.get(pk=self.subscription.pk).ends_at,
            original_expiry + timedelta(days=self.plan.duration_days),
        )

    @override_settings(MERCADOPAGO_WEBHOOK_SECRET=SECRET)
    @patch("billing.providers.mercadopago.get_payment")
    def test_invalid_signature_is_rejected_before_payment_lookup(self, get_payment):
        response = self.post_webhook(signature="ts=123,v1=invalid")

        self.assertEqual(response.status_code, 401)
        get_payment.assert_not_called()
        self.assertEqual(SubscriptionOrder.objects.get(pk=self.order.pk).status, SubscriptionOrder.Status.PENDING)

    @override_settings(MERCADOPAGO_WEBHOOK_SECRET=SECRET)
    @patch("billing.providers.mercadopago.get_payment")
    def test_pending_payment_does_not_activate_order_or_create_license_key(self, get_payment):
        get_payment.return_value = {**self.approved_payment, "status": "pending"}

        response = self.post_webhook()

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["payment"]["status"], "pending")
        self.assertEqual(SubscriptionOrder.objects.get(pk=self.order.pk).status, SubscriptionOrder.Status.PENDING)
        self.assertFalse(LicenseKey.objects.filter(order=self.order).exists())
        self.assertFalse(PixWebhookEvent.objects.exists())

    @override_settings(MERCADOPAGO_WEBHOOK_SECRET=SECRET)
    @patch("billing.providers.mercadopago.get_payment")
    def test_amount_mismatch_does_not_activate_order(self, get_payment):
        get_payment.return_value = {**self.approved_payment, "transaction_amount": 1.00}

        response = self.post_webhook()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(SubscriptionOrder.objects.get(pk=self.order.pk).status, SubscriptionOrder.Status.PENDING)
        self.assertFalse(LicenseKey.objects.filter(order=self.order).exists())

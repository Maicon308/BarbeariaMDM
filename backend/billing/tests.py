import os
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from appointments.models import Barbershop, LicenseKey, Membership, ShopSubscription, SubscriptionOrder, SubscriptionPlan

from .models import PixCharge, PixWebhookEvent
from .providers import banco_inter
from .services import process_pix_webhook


class BancoInterProviderTests(TestCase):
    def test_oauth_and_immediate_charge_use_mtls_and_pix_v2(self):
        cert = Path("/fake/inter.crt")
        key = Path("/fake/inter.key")
        with patch("billing.providers.banco_inter.Path.is_file", return_value=True):
            env = {
                "INTER_CLIENT_ID": "client-id",
                "INTER_CLIENT_SECRET": "client-secret",
                "INTER_CERT_PATH": str(cert),
                "INTER_KEY_PATH": str(key),
                "INTER_PIX_KEY": "billing@example.com",
                "INTER_SANDBOX": "true",
            }
            oauth_response = Mock()
            oauth_response.json.return_value = {"access_token": "access-token", "expires_in": 3600}
            oauth_response.raise_for_status.return_value = None
            charge_response = Mock()
            charge_response.content = b"{}"
            charge_response.json.return_value = {"txid": "MDM" + "a" * 32, "pixCopiaECola": "000201pix"}
            charge_response.raise_for_status.return_value = None
            cache.delete(banco_inter.TOKEN_CACHE_KEY)

            with patch.dict(os.environ, env, clear=False), patch(
                "billing.providers.banco_inter.requests.post", return_value=oauth_response
            ) as oauth_post, patch(
                "billing.providers.banco_inter.requests.request", return_value=charge_response
            ) as api_request:
                txid = "MDM" + "a" * 32
                payload = banco_inter.create_immediate_charge(txid, Decimal("89.90"), "Plano Pro")

            oauth_post.assert_called_once()
            self.assertEqual(oauth_post.call_args.args[0], "https://cdpj-sandbox.partners.bancointer.com.br/oauth/v2/token")
            self.assertEqual(oauth_post.call_args.kwargs["cert"], (str(cert), str(key)))
            self.assertEqual(oauth_post.call_args.kwargs["data"]["grant_type"], "client_credentials")
            self.assertIn("cob.write", oauth_post.call_args.kwargs["data"]["scope"])
            api_request.assert_called_once()
            self.assertEqual(api_request.call_args.args[:2], ("PUT", f"https://cdpj-sandbox.partners.bancointer.com.br/pix/v2/cob/{txid}"))
            self.assertEqual(api_request.call_args.kwargs["cert"], (str(cert), str(key)))
            self.assertEqual(api_request.call_args.kwargs["json"]["valor"]["original"], "89.90")
            self.assertEqual(payload["pixCopiaECola"], "000201pix")


class PixWebhookTests(TestCase):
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
            amount=Decimal("89.90"),
            pix_copy_paste="000201pix",
        )
        self.end_to_end_id = "E" + "1" * 31
        self.payload = {
            "pix": [{
                "txid": self.charge.txid,
                "endToEndId": self.end_to_end_id,
                "valor": "89.90",
            }]
        }
        self.remote_charge = {
            "status": "CONCLUIDA",
            "pix": [{"endToEndId": self.end_to_end_id, "valor": "89.90"}],
        }

    @patch("billing.services.banco_inter.get_immediate_charge")
    def test_webhook_emails_activation_key_and_activates_only_after_key_use(self, verify_charge):
        verify_charge.return_value = self.remote_charge
        original_expiry = self.subscription.ends_at

        with override_settings(
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
            DEFAULT_FROM_EMAIL="billing@example.com",
        ):
            with self.captureOnCommitCallbacks(execute=True):
                first = process_pix_webhook(self.payload)
                second = process_pix_webhook(self.payload)

        self.assertEqual(first, [{"txid": self.charge.txid, "duplicate": False}])
        self.assertEqual(second, [{"txid": self.charge.txid, "duplicate": True}])
        self.assertEqual(ShopSubscription.objects.get(pk=self.subscription.pk).ends_at, original_expiry)
        self.assertEqual(SubscriptionOrder.objects.get(pk=self.order.pk).status, SubscriptionOrder.Status.PAID)
        self.assertEqual(PixCharge.objects.get(pk=self.charge.pk).status, PixCharge.Status.PAID)
        self.assertEqual(PixWebhookEvent.objects.filter(end_to_end_id=self.end_to_end_id).count(), 1)
        self.assertEqual(LicenseKey.objects.filter(order=self.order, is_active=True).count(), 1)
        self.assertIsNotNone(SubscriptionOrder.objects.get(pk=self.order.pk).email_sent_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Sua chave de ativacao unica e:", mail.outbox[0].body)
        verify_charge.assert_called_once_with(self.charge.txid)

        activation_code = mail.outbox[0].body.split("Sua chave de ativacao unica e:\n", 1)[1].split("\n", 1)[0]
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            reverse("shop-license-activate", args=[self.shop.slug]),
            {"license_key": activation_code},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            ShopSubscription.objects.get(pk=self.subscription.pk).ends_at,
            original_expiry + timedelta(days=self.plan.duration_days),
        )

    @patch("billing.services.banco_inter.get_immediate_charge")
    def test_public_webhook_returns_success_after_bank_verification(self, verify_charge):
        verify_charge.return_value = self.remote_charge

        response = self.client.post(reverse("banco-inter-pix-webhook"), self.payload, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["received"], 1)

    @patch("billing.services.banco_inter.get_immediate_charge")
    def test_unconfirmed_or_forged_payment_does_not_activate_subscription(self, verify_charge):
        verify_charge.return_value = {"status": "ATIVA", "pix": []}

        with self.assertRaises(ValueError):
            process_pix_webhook(self.payload)

        self.assertEqual(SubscriptionOrder.objects.get(pk=self.order.pk).status, SubscriptionOrder.Status.PENDING)
        self.assertEqual(PixCharge.objects.get(pk=self.charge.pk).status, PixCharge.Status.PENDING)

import logging
import os

from django.core.management.base import BaseCommand, CommandError

from billing.providers import banco_inter


logger = logging.getLogger("billing.inter")


class Command(BaseCommand):
    help = "Registra no Banco Inter o webhook Pix configurado para este ambiente."

    def handle(self, *args, **options):
        callback_url = os.getenv("INTER_WEBHOOK_URL", "").strip()
        if not callback_url:
            raise CommandError("Defina INTER_WEBHOOK_URL com a URL HTTPS pública do webhook.")
        if not banco_inter.is_configured():
            raise CommandError("Configure credenciais, chave Pix e certificado mTLS antes de registrar o webhook.")
        try:
            result = banco_inter.register_pix_webhook(callback_url)
        except banco_inter.InterApiError as error:
            logger.exception("Falha ao registrar webhook Pix no Inter")
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(f"Webhook Pix registrado: {callback_url}"))
        return result

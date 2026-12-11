import uuid
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError

from billing.providers import mercadopago


class Command(BaseCommand):
    help = "Cria um pagamento Pix real de diagnóstico no Mercado Pago (não o pague)."

    def add_arguments(self, parser):
        parser.add_argument("valor")
        parser.add_argument("email")

    def handle(self, *args, **options):
        try:
            raw_amount = Decimal(options["valor"])
            amount = raw_amount.quantize(Decimal("0.01"))
        except (InvalidOperation, TypeError):
            raise CommandError("Informe um valor numérico com até duas casas decimais.") from None
        if not raw_amount.is_finite() or raw_amount != amount:
            raise CommandError("Informe um valor numérico com até duas casas decimais.")
        if amount <= 0:
            raise CommandError("O valor do teste deve ser maior que zero.")

        email = options["email"].strip().lower()
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError(f"E-mail inválido: {error}") from error
        if not mercadopago.is_configured():
            raise CommandError("Defina MERCADOPAGO_ACCESS_TOKEN no .env antes do teste.")

        external_reference = f"diagnostico-{uuid.uuid4().hex}"
        idempotency_key = str(uuid.uuid4())
        self.stdout.write(
            self.style.WARNING(
                f"Criando Pix de diagnóstico de R$ {amount:.2f} para {email}. "
                "O pagamento só será movimentado se alguém pagar o QR Code."
            )
        )
        try:
            payment = mercadopago.create_pix_payment(
                amount=amount,
                description="Teste técnico de Pix - Barbearia MDM",
                payer_email=email,
                external_reference=external_reference,
                idempotency_key=idempotency_key,
            )
        except mercadopago.MercadoPagoApiError as error:
            raise CommandError(f"Falha na API do Mercado Pago: {error}") from error

        payment_id = str(payment.get("id", "")).strip()
        transaction_data = (payment.get("point_of_interaction") or {}).get("transaction_data") or {}
        copy_paste = str(transaction_data.get("qr_code", "")).strip()
        if not payment_id or not copy_paste:
            raise CommandError("A API respondeu, mas não retornou o ID e o Pix Copia e Cola.")

        self.stdout.write(self.style.SUCCESS(f"Token aceito. ID do pagamento: {payment_id}"))
        self.stdout.write(f"Início do Pix Copia e Cola: {copy_paste[:24]}...")
        self.stdout.write("Não pague esse Pix de diagnóstico.")

import smtplib
from email.utils import parseaddr

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.mail.backends.smtp import EmailBackend
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError


def smtp_error_detail(error):
    code = getattr(error, "smtp_code", None)
    response = getattr(error, "smtp_error", None)
    if isinstance(response, bytes):
        response = response.decode("utf-8", errors="replace")
    if response:
        return f"SMTP {code}: {response}" if code else str(response)
    return str(error)


class Command(BaseCommand):
    help = "Testa o envio de uma mensagem usando as credenciais Gmail do ambiente."

    def add_arguments(self, parser):
        parser.add_argument("email_destino")

    def handle(self, *args, **options):
        recipient = options["email_destino"].strip()
        try:
            validate_email(recipient)
        except ValidationError as error:
            raise CommandError(f"E-mail de destino inválido: {error}") from error

        if settings.EMAIL_HOST.lower() != "smtp.gmail.com":
            raise CommandError("EMAIL_HOST deve ser smtp.gmail.com para este diagnóstico.")
        if settings.EMAIL_PORT != 587 or not settings.EMAIL_USE_TLS:
            raise CommandError("Gmail SMTP exige EMAIL_PORT=587 e EMAIL_USE_TLS=true.")
        if not settings.EMAIL_HOST_USER:
            raise CommandError("Defina EMAIL_HOST_USER com o endereço Gmail autenticado.")
        app_password = settings.EMAIL_HOST_PASSWORD.replace(" ", "")
        if len(app_password) != 16:
            raise CommandError("EMAIL_HOST_PASSWORD deve conter a senha de app do Gmail com 16 caracteres.")
        sender_email = parseaddr(settings.DEFAULT_FROM_EMAIL)[1]
        if sender_email.casefold() != settings.EMAIL_HOST_USER.casefold():
            raise CommandError("DEFAULT_FROM_EMAIL deve ser igual a EMAIL_HOST_USER no teste Gmail.")

        backend = EmailBackend(
            host=settings.EMAIL_HOST,
            port=settings.EMAIL_PORT,
            username=settings.EMAIL_HOST_USER,
            password=app_password,
            use_tls=settings.EMAIL_USE_TLS,
            timeout=20,
            fail_silently=False,
        )
        message = EmailMessage(
            subject="Teste de envio Gmail - Barbearia MDM",
            body=(
                "Este é um e-mail de teste do sistema Barbearia MDM.\n\n"
                "Chave fictícia de ativação (não ativa nenhum plano):\n"
                "TESTE-GMAIL-NAO-ATIVAR\n"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
            connection=backend,
        )
        self.stdout.write(
            f"Conectando a {settings.EMAIL_HOST}:{settings.EMAIL_PORT} como {settings.EMAIL_HOST_USER}..."
        )
        try:
            sent = message.send(fail_silently=False)
        except smtplib.SMTPAuthenticationError as error:
            backend.close()
            raise CommandError(
                f"Falha de autenticação Gmail ({smtp_error_detail(error)}). Confira o usuário e a senha de app."
            ) from error
        except (smtplib.SMTPException, OSError, TimeoutError) as error:
            backend.close()
            raise CommandError(f"Falha de conexão/envio Gmail ({smtp_error_detail(error)}).") from error
        finally:
            backend.close()

        if sent != 1:
            raise CommandError("O Gmail não confirmou o envio da mensagem de teste.")
        self.stdout.write(self.style.SUCCESS(f"E-mail de teste enviado para {recipient}."))

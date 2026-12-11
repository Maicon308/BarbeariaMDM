from io import StringIO
import smtplib
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings


class GmailDiagnosticCommandTests(SimpleTestCase):
    @override_settings(
        EMAIL_HOST="smtp.gmail.com",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_HOST_USER="sender@gmail.com",
        EMAIL_HOST_PASSWORD="abcdefghijklmnop",
        DEFAULT_FROM_EMAIL="sender@gmail.com",
    )
    @patch("notifications.management.commands.testar_email_gmail.EmailBackend")
    def test_command_sends_a_message_with_a_fictitious_activation_key(self, email_backend):
        email_backend.return_value.send_messages.return_value = 1
        output = StringIO()

        call_command("testar_email_gmail", "destination@example.com", stdout=output)

        email_backend.assert_called_once_with(
            host="smtp.gmail.com",
            port=587,
            username="sender@gmail.com",
            password="abcdefghijklmnop",
            use_tls=True,
            timeout=20,
            fail_silently=False,
        )
        message = email_backend.return_value.send_messages.call_args.args[0][0]
        self.assertIn("TESTE-GMAIL-NAO-ATIVAR", message.body)
        self.assertEqual(message.to, ["destination@example.com"])
        self.assertIn("E-mail de teste enviado", output.getvalue())

    @override_settings(
        EMAIL_HOST="smtp.gmail.com",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_HOST_USER="sender@gmail.com",
        EMAIL_HOST_PASSWORD="short",
        DEFAULT_FROM_EMAIL="sender@gmail.com",
    )
    def test_command_explains_when_the_app_password_is_not_16_characters(self):
        with self.assertRaisesMessage(CommandError, "senha de app do Gmail com 16 caracteres"):
            call_command("testar_email_gmail", "destination@example.com", stdout=StringIO())

    @override_settings(
        EMAIL_HOST="smtp.gmail.com",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_HOST_USER="sender@gmail.com",
        EMAIL_HOST_PASSWORD="abcdefghijklmnop",
        DEFAULT_FROM_EMAIL="sender@gmail.com",
    )
    @patch("notifications.management.commands.testar_email_gmail.EmailBackend")
    def test_command_reports_gmail_authentication_error_details(self, email_backend):
        email_backend.return_value.send_messages.side_effect = smtplib.SMTPAuthenticationError(
            535, b"5.7.8 Username and Password not accepted"
        )

        with self.assertRaisesMessage(CommandError, "SMTP 535: 5.7.8 Username and Password not accepted"):
            call_command("testar_email_gmail", "destination@example.com", stdout=StringIO())

    @override_settings(
        EMAIL_HOST="smtp.gmail.com",
        EMAIL_PORT=465,
        EMAIL_USE_TLS=True,
        EMAIL_HOST_USER="sender@gmail.com",
        EMAIL_HOST_PASSWORD="abcdefghijklmnop",
        DEFAULT_FROM_EMAIL="sender@gmail.com",
    )
    def test_command_explains_the_required_gmail_port_and_tls(self):
        with self.assertRaisesMessage(CommandError, "EMAIL_PORT=587 e EMAIL_USE_TLS=true"):
            call_command("testar_email_gmail", "destination@example.com", stdout=StringIO())

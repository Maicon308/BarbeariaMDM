from django.apps import AppConfig


class AppointmentsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "appointments"
    verbose_name = "Gestão da Barbearia"

    def ready(self):
        from . import signals  # noqa: F401

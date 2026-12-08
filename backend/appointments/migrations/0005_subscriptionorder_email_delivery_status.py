from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("appointments", "0004_default_subscription_plans")]

    operations = [
        migrations.AddField(
            model_name="subscriptionorder",
            name="email_sent_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="subscriptionorder",
            name="email_delivery_error",
            field=models.CharField(blank=True, max_length=255),
        ),
    ]

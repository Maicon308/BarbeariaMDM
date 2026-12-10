from django.db import migrations, models


def create_monthly_plans(apps, schema_editor):
    Plan = apps.get_model("appointments", "SubscriptionPlan")
    database = schema_editor.connection.alias
    Plan.objects.using(database).filter(
        code__in=["months_6", "year_1", "years_3"]
    ).update(is_active=False)

    plans = (
        ("trial_7", "Teste grátis · 7 dias", 7, "0.00", 1, True, True, 0),
        ("starter", "Starter", 30, "49.90", 1, False, True, 1),
        ("pro", "Pro", 30, "89.90", 5, False, True, 2),
        ("master", "Master", 30, "149.90", None, False, True, 3),
    )
    for code, name, days, price, barber_limit, is_trial, is_active, order in plans:
        Plan.objects.using(database).update_or_create(
            code=code,
            defaults={
                "name": name,
                "duration_days": days,
                "price": price,
                "barber_limit": barber_limit,
                "is_trial": is_trial,
                "is_active": is_active,
                "display_order": order,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("appointments", "0006_customeraccount_membership_expires_at_client_account_and_more")]

    operations = [
        migrations.AddField(
            model_name="membership",
            name="starts_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="subscriptionplan",
            name="barber_limit",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="subscriptionplan",
            name="code",
            field=models.CharField(
                choices=[
                    ("trial_7", "Teste de 7 dias"),
                    ("starter", "Starter"),
                    ("pro", "Pro"),
                    ("master", "Master"),
                    ("months_6", "6 meses"),
                    ("year_1", "1 ano"),
                    ("years_3", "3 anos"),
                ],
                max_length=16,
                unique=True,
            ),
        ),
        migrations.RunPython(create_monthly_plans, migrations.RunPython.noop),
    ]

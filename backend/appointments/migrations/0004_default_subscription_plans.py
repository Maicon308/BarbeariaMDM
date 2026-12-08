from django.db import migrations


def create_subscription_plans(apps, schema_editor):
    Plan = apps.get_model("appointments", "SubscriptionPlan")
    database = schema_editor.connection.alias
    plans = (
        ("trial_7", "Teste gr\u00e1tis \u00b7 7 dias", 7, "0.00", True, True, 0),
        ("months_6", "Plano semestral · 6 meses", 183, "179.40", False, True, 1),
        ("year_1", "Plano anual · 1 ano", 365, "299.00", False, True, 2),
        ("years_3", "Plano trienal · 3 anos", 1095, "719.00", False, True, 3),
    )
    for code, name, days, price, is_trial, is_active, order in plans:
        Plan.objects.using(database).update_or_create(
            code=code,
            defaults={
                "name": name,
                "duration_days": days,
                "price": price,
                "is_trial": is_trial,
                "is_active": is_active,
                "display_order": order,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("appointments", "0003_platformbillingsettings_subscriptionplan_and_more")]

    operations = [migrations.RunPython(create_subscription_plans, migrations.RunPython.noop)]

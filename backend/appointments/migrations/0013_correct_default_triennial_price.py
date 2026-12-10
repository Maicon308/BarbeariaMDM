from django.db import migrations


def correct_seeded_triennial_price(apps, schema_editor):
    SubscriptionPlan = apps.get_model("appointments", "SubscriptionPlan")
    SubscriptionPlan.objects.using(schema_editor.connection.alias).filter(
        code="years_3",
        price="719.00",
    ).update(price="710.00")


class Migration(migrations.Migration):
    dependencies = [("appointments", "0012_alter_platformbillingsettings_pix_city_and_more")]

    operations = [migrations.RunPython(correct_seeded_triennial_price, migrations.RunPython.noop)]

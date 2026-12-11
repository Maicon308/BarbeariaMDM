import uuid

from django.db import migrations, models


def populate_idempotency_keys(apps, schema_editor):
    PixCharge = apps.get_model("billing", "PixCharge")
    database = schema_editor.connection.alias
    for charge in PixCharge.objects.using(database).filter(idempotency_key__isnull=True).iterator():
        PixCharge.objects.using(database).filter(pk=charge.pk).update(idempotency_key=str(uuid.uuid4()))


class Migration(migrations.Migration):

    dependencies = [
        ('billing', '0002_alter_pixcharge_options_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='pixcharge',
            name='idempotency_key',
            field=models.CharField(blank=True, editable=False, max_length=36, null=True, verbose_name='Chave de idempotência'),
        ),
        migrations.RunPython(populate_idempotency_keys, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='pixcharge',
            name='idempotency_key',
            field=models.CharField(default=uuid.uuid4, editable=False, max_length=36, unique=True, verbose_name='Chave de idempotência'),
        ),
        migrations.AddField(
            model_name='pixcharge',
            name='provider_payment_id',
            field=models.CharField(blank=True, max_length=64, null=True, unique=True, verbose_name='ID do pagamento Mercado Pago'),
        ),
        migrations.AddField(
            model_name='pixcharge',
            name='qr_code_base64',
            field=models.TextField(blank=True, verbose_name='QR Code em Base64'),
        ),
        migrations.AddField(
            model_name='pixwebhookevent',
            name='payment_id',
            field=models.CharField(blank=True, max_length=64, null=True, unique=True, verbose_name='ID do pagamento'),
        ),
        migrations.AlterField(
            model_name='pixwebhookevent',
            name='end_to_end_id',
            field=models.CharField(blank=True, max_length=36, null=True, unique=True, verbose_name='Identificador Pix anterior'),
        ),
    ]

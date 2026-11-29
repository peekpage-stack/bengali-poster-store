# Generated manually — adds dispatch_date to orders_order

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0006_order_extended_status_and_return_request'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='dispatch_date',
            field=models.DateField(
                blank=True,
                help_text='Manual dispatch date when shipment was handed to courier.',
                null=True,
            ),
        ),
    ]

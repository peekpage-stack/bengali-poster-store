# Generated manually — adds tracking_url to orders_order

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0004_order_order_created_status_idx'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='tracking_url',
            field=models.URLField(
                blank=True,
                default='',
                help_text='Deep-link URL to the courier tracking page (optional).',
                max_length=500,
            ),
        ),
    ]

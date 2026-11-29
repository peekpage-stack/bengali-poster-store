# Generated manually for payment status choices and refund rejection reason

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0002_rename_paymenttransaction_order_status_idx_payments_pa_order_i_ed562a_idx_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='paymenttransaction',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Pending'),
                    ('SUCCESS', 'Successful'),
                    ('FAILED', 'Failed'),
                    ('REFUNDED', 'Refunded'),
                    ('PARTIALLY_REFUNDED', 'Partially Refunded'),
                ],
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='refundrequest',
            name='rejection_reason',
            field=models.TextField(blank=True, default=''),
        ),
    ]

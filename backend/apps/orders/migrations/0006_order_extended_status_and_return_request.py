from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('orders', '0005_order_tracking_url'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='billing_address',
            field=models.TextField(blank=True, default='', help_text='Billing address if distinct from shipping address.'),
        ),
        migrations.AddField(
            model_name='order',
            name='payment_method',
            field=models.CharField(blank=True, default='COD', help_text='Payment method (e.g. COD, bKash, Card, Net Banking).', max_length=30),
        ),
        migrations.AddField(
            model_name='order',
            name='payment_status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Payment Pending'),
                    ('PAID', 'Paid'),
                    ('FAILED', 'Failed'),
                    ('REFUNDED', 'Refunded'),
                    ('PARTIALLY_REFUNDED', 'Partially Refunded'),
                ],
                default='PENDING',
                help_text='Separate payment lifecycle status.',
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name='order',
            name='tax_amount',
            field=models.DecimalField(decimal_places=2, default=0, help_text='Tax / VAT component.', max_digits=10),
        ),
        migrations.AlterField(
            model_name='order',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Order Placed'),
                    ('CONFIRMED', 'Confirmed'),
                    ('PROCESSING', 'Processing & Printing'),
                    ('PACKED', 'Packed'),
                    ('SHIPPED', 'Dispatched / In Transit'),
                    ('OUT_FOR_DELIVERY', 'Out for Delivery'),
                    ('DELIVERED', 'Delivered'),
                    ('CANCELLED', 'Cancelled'),
                    ('FAILED_DELIVERY', 'Failed Delivery'),
                    ('RETURNED', 'Returned'),
                    ('REFUNDED', 'Refunded'),
                ],
                default='PROCESSING',
                help_text='Current fulfillment lifecycle state[cite: 1].',
                max_length=30,
            ),
        ),
        migrations.AlterField(
            model_name='orderstatushistory',
            name='new_status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Order Placed'),
                    ('CONFIRMED', 'Confirmed'),
                    ('PROCESSING', 'Processing & Printing'),
                    ('PACKED', 'Packed'),
                    ('SHIPPED', 'Dispatched / In Transit'),
                    ('OUT_FOR_DELIVERY', 'Out for Delivery'),
                    ('DELIVERED', 'Delivered'),
                    ('CANCELLED', 'Cancelled'),
                    ('FAILED_DELIVERY', 'Failed Delivery'),
                    ('RETURNED', 'Returned'),
                    ('REFUNDED', 'Refunded'),
                ],
                max_length=30,
            ),
        ),
        migrations.CreateModel(
            name='ReturnRequest',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reason', models.TextField(help_text="Customer's stated reason for requesting a return.")),
                (
                    'status',
                    models.CharField(
                        choices=[
                            ('PENDING', 'Pending Review'),
                            ('APPROVED', 'Approved'),
                            ('REJECTED', 'Rejected'),
                            ('ITEMS_RECEIVED', 'Items Received'),
                            ('COMPLETED', 'Completed & Refunded'),
                        ],
                        default='PENDING',
                        help_text='Current review/processing state of the return request.',
                        max_length=30,
                    ),
                ),
                ('admin_notes', models.TextField(blank=True, default='', help_text='Internal notes added by administrators reviewing this return.')),
                ('refund_amount', models.DecimalField(decimal_places=2, default=0, help_text='Amount to be refunded upon return completion.', max_digits=10)),
                ('reviewed_by', models.CharField(blank=True, default='', help_text='Username of administrator who reviewed or processed this return.', max_length=255)),
                ('reviewed_at', models.DateTimeField(blank=True, help_text='Timestamp when the return was approved/rejected/completed.', null=True)),
                ('requested_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('customer', models.ForeignKey(help_text='Customer requesting return.', on_delete=django.db.models.deletion.CASCADE, related_name='return_requests', to=settings.AUTH_USER_MODEL)),
                ('order', models.ForeignKey(help_text='Parent order for this return.', on_delete=django.db.models.deletion.CASCADE, related_name='return_requests', to='orders.order')),
            ],
            options={
                'db_table': 'orders_returnrequest',
                'ordering': ['-requested_at'],
                'indexes': [
                    models.Index(fields=['order', 'status'], name='orders_retu_order_i_1e99d3_idx'),
                    models.Index(fields=['customer', 'status'], name='orders_retu_custome_31fb38_idx'),
                ],
            },
        ),
    ]

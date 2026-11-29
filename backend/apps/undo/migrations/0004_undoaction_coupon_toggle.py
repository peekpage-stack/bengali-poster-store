from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('undo', '0003_undoaction_admin_id_status'),
    ]

    operations = [
        migrations.AlterField(
            model_name='undoaction',
            name='action_type',
            field=models.CharField(
                choices=[
                    ('PRODUCT_DELETE', 'Product Deletion'),
                    ('PRODUCT_ARCHIVE', 'Product Archive'),
                    ('ORDER_CANCEL', 'Order Cancellation'),
                    ('CUSTOMER_BAN', 'Customer Ban'),
                    ('CUSTOMER_DELETE', 'Customer Deletion'),
                    ('CATEGORY_DELETE', 'Category Deletion'),
                    ('COLLECTION_DELETE', 'Collection Deletion'),
                    ('COUPON_DELETE', 'Coupon Deletion'),
                    ('COUPON_TOGGLE', 'Coupon Status Change'),
                    ('STOCK_ADJUSTMENT', 'Stock Adjustment'),
                    ('ADMIN_DELETE', 'Admin User Deletion'),
                ],
                max_length=30,
            ),
        ),
    ]

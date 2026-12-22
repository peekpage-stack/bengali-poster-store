from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('undo', '0004_undoaction_coupon_toggle'),
    ]

    operations = [
        migrations.AddField(
            model_name='undoaction',
            name='description',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='undoaction',
            name='restored_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='undoaction',
            name='action_type',
            field=models.CharField(
                choices=[
                    ('PRODUCT_DELETE', 'Product Deletion'),
                    ('PRODUCT_ARCHIVE', 'Product Archive'),
                    ('BULK_PRODUCT_ARCHIVE', 'Bulk Product Deletion/Archive'),
                    ('ORDER_CANCEL', 'Order Cancellation'),
                    ('CUSTOMER_BAN', 'Customer Ban'),
                    ('CUSTOMER_DELETE', 'Customer Deletion'),
                    ('BULK_CUSTOMER_DELETE', 'Bulk Customer Deletion'),
                    ('CATEGORY_DELETE', 'Category Deletion'),
                    ('COLLECTION_DELETE', 'Collection Deletion'),
                    ('COUPON_DELETE', 'Coupon Deletion'),
                    ('COUPON_TOGGLE', 'Coupon Status Change'),
                    ('STOCK_ADJUSTMENT', 'Stock Adjustment'),
                    ('ADMIN_DELETE', 'Admin User Deletion'),
                    ('ADMIN_ROLE_DELETE', 'Admin Role Deletion'),
                    ('BACKUP_DELETE', 'Backup Log Deletion'),
                    ('NOTIFICATION_DELETE', 'Notification Deletion'),
                    ('SITE_CONTENT_DELETE', 'Site Content Deletion'),
                    ('SITE_SETTING_DELETE', 'Site Setting Deletion'),
                    ('SOCIAL_LINK_DELETE', 'Social Link Deletion'),
                ],
                max_length=32,
            ),
        ),
    ]

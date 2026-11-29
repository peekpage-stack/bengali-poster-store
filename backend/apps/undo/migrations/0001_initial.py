# -*- coding: utf-8 -*-
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='UndoAction',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action_id', models.CharField(db_index=True, max_length=128, unique=True)),
                ('action_type', models.CharField(choices=[('PRODUCT_DELETE', 'Product Deletion'), ('PRODUCT_ARCHIVE', 'Product Archive'), ('ORDER_CANCEL', 'Order Cancellation'), ('CUSTOMER_BAN', 'Customer Ban'), ('CATEGORY_DELETE', 'Category Deletion'), ('COLLECTION_DELETE', 'Collection Deletion'), ('COUPON_DELETE', 'Coupon Deletion'), ('STOCK_ADJUSTMENT', 'Stock Adjustment'), ('ADMIN_DELETE', 'Admin User Deletion')], max_length=30)),
                ('admin_username', models.CharField(max_length=255)),
                ('affected_record_id', models.CharField(max_length=100)),
                ('affected_record_type', models.CharField(help_text="Model name (e.g., 'Poster', 'Order')", max_length=50)),
                ('previous_state', models.JSONField()),
                ('restoration_data', models.JSONField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('expiry_at', models.DateTimeField()),
                ('executed', models.BooleanField(default=False)),
            ],
            options={
                'db_table': 'undo_action',
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='undoaction',
            index=models.Index(fields=['action_id', 'executed'], name='undo_action_id_executed_idx'),
        ),
        migrations.AddIndex(
            model_name='undoaction',
            index=models.Index(fields=['admin_username', 'created_at'], name='undo_admin_created_idx'),
        ),
        migrations.AddIndex(
            model_name='undoaction',
            index=models.Index(fields=['expiry_at'], name='undo_expiry_idx'),
        ),
    ]
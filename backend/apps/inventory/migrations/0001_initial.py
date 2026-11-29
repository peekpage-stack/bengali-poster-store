# -*- coding: utf-8 -*-
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('products', '0003_alter_poster_image'),
        ('orders', '0004_order_order_created_status_idx'),
    ]

    operations = [
        migrations.CreateModel(
            name='StockMovement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('movement_type', models.CharField(choices=[('ADJUSTMENT', 'Manual Adjustment'), ('PURCHASE', 'Purchase Receipt'), ('SALE', 'Sale Deduction'), ('RETURN', 'Customer Return'), ('DAMAGED', 'Damaged Goods'), ('CORRECTION', 'Correction')], max_length=16)),
                ('quantity_change', models.IntegerField(help_text='Positive for additions, negative for deductions')),
                ('running_balance', models.PositiveIntegerField()),
                ('reason', models.CharField(blank=True, max_length=255)),
                ('admin', models.CharField(help_text='Username of admin making the adjustment', max_length=255)),
                ('note', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('order', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='stock_movements', to='orders.order')),
                ('poster', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stock_movements', to='products.poster')),
            ],
            options={
                'db_table': 'inventory_stockmovement',
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='stockmovement',
            index=models.Index(fields=['poster', 'created_at'], name='stockmovement_poster_created_idx'),
        ),
        migrations.AddIndex(
            model_name='stockmovement',
            index=models.Index(fields=['movement_type', 'created_at'], name='stockmovement_type_created_idx'),
        ),
    ]
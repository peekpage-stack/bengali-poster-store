# Generated manually — adds extended product fields to products_poster

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0005_rename_category_active_display_idx_products_ca_is_acti_9a0e2e_idx_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='poster',
            name='description_bn',
            field=models.TextField(blank=True, help_text='Bengali description of the poster.'),
        ),
        migrations.AddField(
            model_name='poster',
            name='sku',
            field=models.CharField(blank=True, help_text='Stock Keeping Unit identifier (e.g., POSTER-001).', max_length=100),
        ),
        migrations.AddField(
            model_name='poster',
            name='tags',
            field=models.CharField(blank=True, help_text="Comma-separated tags for filtering (e.g., 'vintage, art, cinema').", max_length=500),
        ),
        migrations.AddField(
            model_name='poster',
            name='image_alt',
            field=models.CharField(blank=True, help_text='Accessible alternative text for the poster image.', max_length=255),
        ),
        migrations.AddField(
            model_name='poster',
            name='mrp',
            field=models.DecimalField(blank=True, decimal_places=2, help_text='Maximum Retail Price (shown as crossed-out price for discount display).', max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='poster',
            name='cost_price',
            field=models.DecimalField(blank=True, decimal_places=2, help_text='Cost of goods (used for internal profit calculation, not shown to customers).', max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='poster',
            name='low_stock_threshold',
            field=models.PositiveIntegerField(default=5, help_text='Alert threshold: products at or below this count are flagged as low stock.'),
        ),
        migrations.AddField(
            model_name='poster',
            name='is_archived',
            field=models.BooleanField(default=False, help_text='Archived products are hidden from both storefront and active admin lists.'),
        ),
        migrations.AddField(
            model_name='poster',
            name='is_featured',
            field=models.BooleanField(default=False, help_text='Marks the product as featured on the homepage.'),
        ),
        migrations.AddField(
            model_name='poster',
            name='is_new_arrival',
            field=models.BooleanField(default=False, help_text='Marks the product as a new arrival.'),
        ),
        migrations.AddField(
            model_name='poster',
            name='is_best_seller',
            field=models.BooleanField(default=False, help_text='Marks the product as a best seller.'),
        ),
    ]

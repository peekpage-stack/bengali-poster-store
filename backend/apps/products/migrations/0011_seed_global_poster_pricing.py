# Data migration: seed default GlobalPosterPricingTier table (A5, A4, A3)

from decimal import Decimal
from django.db import migrations

DEFAULT_GLOBAL_TIERS = (
    ('A5', 1, 3, Decimal('59.00')),
    ('A5', 4, 6, Decimal('49.00')),
    ('A5', 7, None, Decimal('39.00')),
    ('A4', 1, 3, Decimal('69.00')),
    ('A4', 4, 6, Decimal('59.00')),
    ('A4', 7, None, Decimal('49.00')),
    ('A3', 1, 3, Decimal('149.00')),
    ('A3', 4, 6, Decimal('129.00')),
    ('A3', 7, None, Decimal('109.00')),
)


def seed_global_pricing(apps, schema_editor):
    GlobalPosterPricingTier = apps.get_model('products', 'GlobalPosterPricingTier')
    if GlobalPosterPricingTier.objects.exists():
        return
    GlobalPosterPricingTier.objects.bulk_create([
        GlobalPosterPricingTier(
            size=size,
            min_quantity=min_qty,
            max_quantity=max_qty,
            price_per_poster=price,
            is_active=True,
        )
        for size, min_qty, max_qty, price in DEFAULT_GLOBAL_TIERS
    ])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0010_poster_pricing_mode_globalposterpricingtier'),
    ]

    operations = [
        migrations.RunPython(seed_global_pricing, noop_reverse),
    ]

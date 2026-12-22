# Data migration: seed default dynamic poster pricing (A5, A4, A3) for existing posters
# that do not yet have any PosterSizePricing rows configured.

from decimal import Decimal
from django.db import migrations

DEFAULT_PRICING = (
    ('A5', Decimal('59.00'), ((1, 3, Decimal('59.00')), (4, 6, Decimal('49.00')), (7, None, Decimal('39.00')))),
    ('A4', Decimal('69.00'), ((1, 3, Decimal('69.00')), (4, 6, Decimal('59.00')), (7, None, Decimal('49.00')))),
    ('A3', Decimal('149.00'), ((1, 3, Decimal('149.00')), (4, 6, Decimal('129.00')), (7, None, Decimal('109.00')))),
)


def seed_default_pricing(apps, schema_editor):
    Poster = apps.get_model('products', 'Poster')
    PosterSizePricing = apps.get_model('products', 'PosterSizePricing')
    PosterPricingTier = apps.get_model('products', 'PosterPricingTier')

    existing_poster_ids = set(
        PosterSizePricing.objects.values_list('poster_id', flat=True).distinct()
    )
    for poster in Poster.objects.all().iterator():
        if poster.id in existing_poster_ids:
            continue
        for size, base_price, tiers in DEFAULT_PRICING:
            sp = PosterSizePricing.objects.create(
                poster=poster,
                size=size,
                base_price=base_price,
                is_enabled=True,
                bulk_discount_enabled=True,
            )
            PosterPricingTier.objects.bulk_create([
                PosterPricingTier(
                    size_pricing=sp,
                    min_quantity=min_qty,
                    max_quantity=max_qty,
                    tier_price=tier_price,
                    is_active=True,
                )
                for min_qty, max_qty, tier_price in tiers
            ])


def noop_reverse(apps, schema_editor):
    # Preserve admin-configured pricing on rollback of data seed
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0008_poster_allow_bulk_purchase_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_default_pricing, noop_reverse),
    ]

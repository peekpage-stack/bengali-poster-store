from decimal import Decimal
from django.db import migrations


DEFAULT_MATERIALS = [
    ('Premium Matte Paper', 'Smooth low-glare matte finish ideal for Bengali typography and art prints.', 0),
    ('Glossy Paper', 'Vibrant high-sheen photographic paper finish.', 1),
    ('Art Paper', 'Heavyweight textured art paper.', 2),
    ('Canvas', 'Woven textured canvas print surface.', 3),
    ('Wooden Frame', 'Solid wooden frame finish.', 4),
    ('Premium MDF', 'Engineered smooth MDF frame construction.', 5),
    ('Acrylic Protection', 'Lightweight shatter-resistant clear acrylic front sheet.', 6),
]

REFERENCE_SIZES = [
    ('A5', 'A5', '14.8 × 21 cm', Decimal('59.00'), Decimal('299.00'), False, 0),
    ('A4', 'A4', '21 × 29.7 cm', Decimal('69.00'), Decimal('499.00'), True, 1),
    ('A3', 'A3', '29.7 × 42 cm', Decimal('149.00'), Decimal('999.00'), False, 2),
]


def seed_defaults(apps, schema_editor):
    FrameType = apps.get_model('products', 'FrameType')
    GlobalPricingProfile = apps.get_model('products', 'GlobalPricingProfile')
    GlobalPricingSize = apps.get_model('products', 'GlobalPricingSize')
    GlobalPricingProfileTier = apps.get_model('products', 'GlobalPricingProfileTier')
    GlobalPosterPricingTier = apps.get_model('products', 'GlobalPosterPricingTier')
    ProductMaterial = apps.get_model('products', 'ProductMaterial')
    Poster = apps.get_model('products', 'Poster')

    FrameType.objects.get_or_create(
        code='STANDARD_FRAME',
        defaults={
            'name': 'Standard Frame',
            'description': 'Global frame pricing configuration for framed posters.',
            'is_default': True,
            'is_active': True,
            'display_order': 0,
        },
    )

    profile = GlobalPricingProfile.objects.filter(is_default=True).first()
    if not profile:
        profile = GlobalPricingProfile.objects.create(
            name='Standard Pricing',
            slug='standard-pricing',
            description='Default global pricing profile with A5/A4/A3 poster & frame prices.',
            is_default=True,
            is_active=True,
            allow_framed=True,
            allow_unframed=True,
            frame_pricing_mode='ADDITIONAL',
        )

    if not GlobalPricingSize.objects.filter(profile=profile).exists():
        legacy_tiers = list(GlobalPosterPricingTier.objects.filter(is_active=True).order_by('size', 'min_quantity'))
        by_size = {}
        for lt in legacy_tiers:
            by_size.setdefault(lt.size, []).append(lt)

        for code, name, dims, def_base, def_frame, popular, order in REFERENCE_SIZES:
            matched = by_size.get(code, [])
            base_p = def_base
            if matched:
                t1 = next((t for t in matched if t.min_quantity <= 1 and (t.max_quantity is None or t.max_quantity >= 1)), matched[0])
                base_p = t1.price_per_poster
            gsize = GlobalPricingSize.objects.create(
                profile=profile,
                size_code=code,
                name=name,
                dimensions=dims,
                is_popular=popular,
                base_price=base_p,
                frame_price=def_frame,
                allow_framed=True,
                allow_unframed=True,
                is_enabled=True,
                bulk_discount_enabled=True,
                display_order=order,
            )
            if matched:
                GlobalPricingProfileTier.objects.bulk_create([
                    GlobalPricingProfileTier(
                        pricing_size=gsize,
                        min_quantity=t.min_quantity,
                        max_quantity=t.max_quantity,
                        price_per_poster=t.price_per_poster,
                        is_active=t.is_active,
                    )
                    for t in matched
                ])
            else:
                GlobalPricingProfileTier.objects.create(
                    pricing_size=gsize,
                    min_quantity=1,
                    max_quantity=None,
                    price_per_poster=base_p,
                    is_active=True,
                )

    Poster.objects.filter(pricing_profile__isnull=True).update(pricing_profile=profile)

    for mat_name, mat_desc, order in DEFAULT_MATERIALS:
        ProductMaterial.objects.get_or_create(
            name=mat_name,
            defaults={
                'description': mat_desc,
                'is_active': True,
                'display_order': order,
            },
        )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0013_frametype_globalpricingprofile_productmaterial_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_defaults, noop),
    ]

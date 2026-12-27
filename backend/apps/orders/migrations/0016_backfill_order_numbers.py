from django.db import migrations


def backfill_order_numbers(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    OrderSequence = apps.get_model('orders', 'OrderSequence')

    counters = {}
    for seq in OrderSequence.objects.all():
        counters[seq.year] = seq.last_value

    orders = Order.objects.filter(order_number__isnull=True).order_by('created_at', 'pk')
    for order in orders:
        year = order.created_at.year if order.created_at else 2026
        next_val = counters.get(year, 0) + 1
        candidate = f"PP-{year}-{next_val:06d}"
        while Order.objects.filter(order_number=candidate).exists():
            next_val += 1
            candidate = f"PP-{year}-{next_val:06d}"
        counters[year] = next_val
        order.order_number = candidate
        order.save(update_fields=['order_number'])

    for year, val in counters.items():
        OrderSequence.objects.update_or_create(
            year=year,
            defaults={'last_value': val},
        )


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('orders', '0015_ordersequence_order_invoice_generated_at_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_order_numbers, reverse_noop),
    ]

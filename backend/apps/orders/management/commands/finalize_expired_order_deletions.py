from django.core.management.base import BaseCommand
from apps.orders.services.deletion import finalize_expired_order_deletions


class Command(BaseCommand):
    help = 'Finalize any scheduled order deletions whose 15-minute cancellation window has expired.'

    def handle(self, *args, **options):
        count = finalize_expired_order_deletions()
        self.stdout.write(self.style.SUCCESS(f'Finalized {count} expired order deletion(s).'))

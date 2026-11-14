"""
Django Management Command: seed_posters
---------------------------------------
Populates the local PostgreSQL database with initial Bengali posters across
multiple categories to support local development and frontend testing[cite: 1].

Usage:
    python manage.py seed_posters
"""

from decimal import Decimal
from django.core.management.base import BaseCommand
from apps.products.models import Poster


class Command(BaseCommand):
    help = 'Seeds initial sample Bengali posters into the local PostgreSQL database'

    def handle(self, *args, **options):
        sample_posters = [
            {
                'title': 'Apur Sansar (The World of Apu)',
                'bengali_title': 'অপুর সংসার',
                'description': (
                    'Iconic 1959 Satyajit Ray masterpiece cinema poster print. '
                    'Featuring Soumitra Chatterjee and Sharmila Tagore, reproduced on '
                    '300 GSM archival textured matte paper.'
                ),
                'category': 'Classic Cinema',
                'base_price': Decimal('399.00'),
                'stock': 25,
            },
            {
                'title': 'Charulata - The Lonely Wife',
                'bengali_title': 'চারুলতা',
                'description': (
                    'Minimalist Victorian Kolkata artistic wall print inspired by '
                    'Rabindranath Tagore’s Nastanirh and Satyajit Ray’s acclaimed direction. '
                    'Fine art giclée print.'
                ),
                'category': 'Classic Cinema',
                'base_price': Decimal('449.00'),
                'stock': 18,
            },
            {
                'title': 'Meghe Dhaka Tara (The Cloud-Capped Star)',
                'bengali_title': 'মেঘে ঢাকা তারা',
                'description': (
                    'Ritwik Ghatak’s monumental Partition drama tribute artwork. '
                    'High-contrast silhouette typography and vintage screenprint style.'
                ),
                'category': 'Classic Cinema',
                'base_price': Decimal('399.00'),
                'stock': 15,
            },
            {
                'title': 'Kolkata Tramway Nostalgia',
                'bengali_title': 'কলকাতা ট্রাম নস্টালজিয়া',
                'description': (
                    'Vintage streetscape artwork of the College Street and Esplanade tram routes. '
                    'Warm sepia and heritage water-color reproduction.'
                ),
                'category': 'Vintage Kolkata',
                'base_price': Decimal('349.00'),
                'stock': 4,  # Triggers low-stock alert (< 5)
            },
            {
                'title': 'Bidrohi - Kazi Nazrul Islam',
                'bengali_title': 'বিদ্রোহী - কাজী নজরুল ইসলাম',
                'description': (
                    'Bold calligraphic poster displaying verses from the revolutionary poem "Bidrohi". '
                    'Printed on heavy cardstock with gold-foil accents.'
                ),
                'category': 'Literature & Poetry',
                'base_price': Decimal('299.00'),
                'stock': 30,
            },
            {
                'title': 'Bhooter Raja Dilo Bor',
                'bengali_title': 'ভূতের রাজা দিল বর',
                'description': (
                    'Vibrant Goopy Gyne Bagha Byne musical scene illustration. '
                    'Playful folk art inspired by Upendrakishore Ray Chowdhury.'
                ),
                'category': 'Classic Cinema',
                'base_price': Decimal('349.00'),
                'stock': 2,  # Triggers low-stock alert (< 5)
            },
        ]

        created_count = 0
        existing_count = 0

        for item in sample_posters:
            poster, created = Poster.objects.get_or_create(
                title=item['title'],
                defaults={
                    'bengali_title': item['bengali_title'],
                    'description': item['description'],
                    'category': item['category'],
                    'base_price': item['base_price'],
                    'stock': item['stock'],
                    'image': 'posters/placeholder.jpg',
                    'is_active': True,
                }
            )
            if created:
                created_count += 1
            else:
                existing_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Poster seeding complete: {created_count} created, {existing_count} already existed.'
            )
        )
"""
Django Management Command: create_mongo_admin
---------------------------------------------
Directly provisions an administrator account in MongoDB Atlas (or local MongoDB)
using bcrypt password hashing[cite: 1].

Usage:
    python manage.py create_mongo_admin --username <username> --password <password>
"""

from datetime import datetime, timezone
import bcrypt
from django.core.management.base import BaseCommand
from apps.admin_auth.mongo import get_admin_collection


class Command(BaseCommand):
    help = 'Provisions a new administrator account directly into MongoDB'

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            type=str,
            required=True,
            help='Username for the administrative account'
        )
        parser.add_argument(
            '--password',
            type=str,
            required=True,
            help='Plain-text password to hash and store'
        )

    def handle(self, *args, **options):
        username = options['username'].strip()
        password = options['password'].strip()

        if not username or not password:
            self.stderr.write(self.style.ERROR('Error: Both username and password must be non-empty.'))
            return

        admin_col = get_admin_collection()

        # Check if the administrative account already exists
        if admin_col.find_one({'username': username}):
            self.stdout.write(
                self.style.WARNING(f'Admin user "{username}" already exists in MongoDB.')
            )
            return

        # Hash password securely using bcrypt with auto-generated salt
        salt = bcrypt.gensalt(rounds=12)
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

        # Insert new administrative document
        admin_doc = {
            'username': username,
            'password': hashed_password,
            'role': 'admin',
            'created_at': datetime.now(timezone.utc)
        }
        admin_col.insert_one(admin_doc)

        self.stdout.write(
            self.style.SUCCESS(f'Successfully created admin account "{username}" in MongoDB.')
        )
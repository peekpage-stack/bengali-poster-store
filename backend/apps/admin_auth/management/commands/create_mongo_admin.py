from datetime import datetime, timezone
import getpass
import re

import bcrypt
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from pymongo.errors import DuplicateKeyError

from apps.admin_auth.mongo import get_admin_collection


class Command(BaseCommand):
    help = 'Interactively provisions an administrator account in MongoDB'

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            type=str,
            help='Administrator username; prompted if omitted',
        )

    def handle(self, *args, **options):
        username = (options.get('username') or input('Administrator username: ')).strip()
        if not re.fullmatch(r'[A-Za-z0-9._-]{3,64}', username):
            raise CommandError(
                'Username must be 3-64 characters using letters, numbers, dot, underscore, or hyphen.'
            )

        password = getpass.getpass('Administrator password: ')
        confirmation = getpass.getpass('Confirm administrator password: ')
        if password != confirmation:
            raise CommandError('Passwords do not match.')
        if len(password.encode('utf-8')) < 12:
            raise CommandError('Administrator passwords must be at least 12 bytes.')
        if len(password.encode('utf-8')) > 72:
            raise CommandError('Administrator passwords must not exceed 72 UTF-8 bytes.')
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError('; '.join(error.messages)) from error

        collection = get_admin_collection()
        duplicates = list(collection.aggregate([
            {
                '$group': {
                    '_id': '$username',
                    'count': {'$sum': 1},
                },
            },
            {'$match': {'count': {'$gt': 1}}},
            {'$limit': 10},
        ]))
        if duplicates:
            duplicate_names = ', '.join(str(item['_id']) for item in duplicates)
            raise CommandError(
                'Duplicate administrator usernames prevent creating the unique index: '
                f'{duplicate_names}. Resolve them manually; no accounts were changed.'
            )

        collection.create_index(
            'username',
            unique=True,
            name='admin_username_unique',
        )
        if collection.find_one({'username': username}):
            raise CommandError(f'Administrator "{username}" already exists.')

        password_hash = bcrypt.hashpw(
            password.encode('utf-8'),
            bcrypt.gensalt(rounds=12),
        ).decode('utf-8')
        try:
            collection.insert_one({
                'username': username,
                'password': password_hash,
                'role': 'admin',
                'admin_role': 'super_admin',
                'token_version': 0,
                'created_at': datetime.now(timezone.utc),
            })
        except DuplicateKeyError as error:
            raise CommandError(f'Administrator "{username}" already exists.') from error

        self.stdout.write(self.style.SUCCESS(f'Administrator "{username}" created.'))

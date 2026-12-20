from datetime import datetime, timedelta, timezone
from io import StringIO
from unittest.mock import Mock, patch

import bcrypt
import jwt
from django.conf import settings
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .permissions import ADMIN_ACCESS_COOKIE_NAME


class MongoAdminAuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = {
            '_id': 'admin-id',
            'username': 'store-admin',
            'password': bcrypt.hashpw(b'correct horse battery staple', bcrypt.gensalt()).decode(),
            'role': 'admin',
            'token_version': 0,
        }
        self.admin_collection = Mock()
        self.admin_collection.find_one.side_effect = lambda query: (
            self.admin if query.get('username') == self.admin['username'] else None
        )
        self.audit_collection = Mock()
        self.client = APIClient()

        self.permission_collection_patcher = patch(
            'apps.admin_auth.permissions.get_admin_collection',
            return_value=self.admin_collection,
        )
        self.permission_collection_patcher.start()
        self.addCleanup(self.permission_collection_patcher.stop)

        self.view_collection_patcher = patch(
            'apps.admin_auth.views.get_admin_collection',
            return_value=self.admin_collection,
        )
        self.view_collection_patcher.start()
        self.addCleanup(self.view_collection_patcher.stop)

        self.audit_patcher = patch(
            'apps.admin_auth.views.get_admin_logs_collection',
            return_value=self.audit_collection,
        )
        self.audit_patcher.start()
        self.addCleanup(self.audit_patcher.stop)

    def test_empty_admin_collection_does_not_bootstrap_from_public_login(self):
        self.admin_collection.find_one.return_value = None

        response = self.client.post(
            reverse('admin_login'),
            {'username': 'attacker-chosen', 'password': 'attacker-password'},
            format='json',
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data['error'], 'Invalid administrator username or password.')
        self.admin_collection.insert_one.assert_not_called()
        self.admin_collection.count_documents.assert_not_called()

    def test_login_issues_admin_only_short_lived_token(self):
        response = self.client.post(
            reverse('admin_login'),
            {'username': 'store-admin', 'password': 'correct horse battery staple'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('token', response.data)
        self.assertTrue(response.cookies[ADMIN_ACCESS_COOKIE_NAME]['httponly'])
        self.assertEqual(response.cookies[ADMIN_ACCESS_COOKIE_NAME]['path'], '/api/')
        token = response.cookies[ADMIN_ACCESS_COOKIE_NAME].value
        claims = jwt.decode(
            token,
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithms=['HS256'],
            issuer='peekpage-admin-auth',
            audience='peekpage-admin-api',
        )
        self.assertEqual(claims['token_type'], 'admin_access')
        self.assertEqual(claims['token_version'], 0)
        self.assertLessEqual(
            claims['exp'] - claims['iat'],
            settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES * 60,
        )
        self.audit_collection.insert_one.assert_called_once()
        self.assertNotIn('ip', self.audit_collection.insert_one.call_args.args[0])

    def test_existing_superadmin_account_can_still_sign_in(self):
        self.admin['role'] = 'superadmin'
        response = self.client.post(
            reverse('admin_login'),
            {'username': 'store-admin', 'password': 'correct horse battery staple'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['admin']['admin_role'], 'super_admin')
        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = response.cookies[ADMIN_ACCESS_COOKIE_NAME].value
        verified = self.client.get(reverse('admin_verify_token'))
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(verified.data['admin_role'], 'super_admin')

    def test_invalid_assigned_role_is_rejected_without_server_error(self):
        self.admin['admin_role'] = 'unrecognized-role'
        role_collection = Mock()
        role_collection.find_one.return_value = None

        with patch(
            'apps.admin_auth.roles.get_roles_collection',
            return_value=role_collection,
        ):
            response = self.client.post(
                reverse('admin_login'),
                {'username': 'store-admin', 'password': 'correct horse battery staple'},
                format='json',
            )

        self.assertEqual(response.status_code, 403)
        self.assertIn('invalid role assignment', response.data['error'])
        self.audit_collection.insert_one.assert_not_called()

    def test_admin_login_requires_csrf_and_sets_a_httponly_cookie(self):
        client = APIClient(enforce_csrf_checks=True)
        csrf_response = client.get(reverse('admin_csrf_token'))

        rejected = client.post(
            reverse('admin_login'),
            {'username': 'store-admin', 'password': 'correct horse battery staple'},
            format='json',
        )
        self.assertEqual(rejected.status_code, 403)

        accepted = client.post(
            reverse('admin_login'),
            {'username': 'store-admin', 'password': 'correct horse battery staple'},
            format='json',
            HTTP_X_CSRFTOKEN=csrf_response.data['csrfToken'],
        )

        self.assertEqual(accepted.status_code, 200)
        self.assertTrue(accepted.cookies[ADMIN_ACCESS_COOKIE_NAME]['httponly'])
        self.assertEqual(
            bool(accepted.cookies[ADMIN_ACCESS_COOKIE_NAME]['secure']),
            settings.SESSION_COOKIE_SECURE,
        )
        self.assertIn('csrftoken', csrf_response.cookies)
        self.assertTrue(csrf_response.cookies['csrftoken']['httponly'])

        rejected_logout = client.post(reverse('admin_logout'))
        self.assertEqual(rejected_logout.status_code, 403)

        self.admin_collection.update_one.return_value = Mock(modified_count=1)
        accepted_logout = client.post(
            reverse('admin_logout'),
            HTTP_X_CSRFTOKEN=csrf_response.data['csrfToken'],
        )
        self.assertEqual(accepted_logout.status_code, 204)

    def test_logout_revokes_prior_admin_token(self):
        response = self.client.post(
            reverse('admin_login'),
            {'username': 'store-admin', 'password': 'correct horse battery staple'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        token = response.cookies[ADMIN_ACCESS_COOKIE_NAME].value

        def update_one(query, update):
            self.admin['token_version'] += update['$inc']['token_version']
            return Mock(modified_count=1)

        self.admin_collection.update_one.side_effect = update_one
        logout_response = self.client.post(reverse('admin_logout'))
        self.assertEqual(logout_response.status_code, 204)
        self.assertEqual(logout_response.cookies[ADMIN_ACCESS_COOKIE_NAME]['max-age'], 0)

        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = token
        revoked_response = self.client.get(reverse('admin_verify_token'))
        self.assertIn(revoked_response.status_code, (401, 403))

    def test_expired_customer_or_wrong_purpose_token_cannot_authenticate_admin(self):
        customer_like_token = jwt.encode(
            {
                'username': 'store-admin',
                'role': 'admin',
                'token_type': 'access',
                'token_version': 0,
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'iat': datetime.now(timezone.utc),
                'exp': datetime.now(timezone.utc) + timedelta(minutes=5),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )
        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = customer_like_token
        response = self.client.get(reverse('admin_verify_token'))
        self.assertIn(response.status_code, (401, 403))

    def test_role_permissions_are_enforced_server_side_without_blocking_profile_or_verify(self):
        self.admin['admin_role'] = 'product_manager'
        role_collection = Mock()
        role_collection.find_one.return_value = None
        role_collection.find.return_value = []
        role_collection_patcher = patch(
            'apps.admin_auth.roles.get_roles_collection',
            return_value=role_collection,
        )
        role_collection_patcher.start()
        self.addCleanup(role_collection_patcher.stop)
        management_role_collection_patcher = patch(
            'apps.admin_auth.management_views.get_roles_collection',
            return_value=role_collection,
        )
        management_role_collection_patcher.start()
        self.addCleanup(management_role_collection_patcher.stop)

        token = jwt.encode(
            {
                'username': 'store-admin',
                'role': 'admin',
                'token_type': 'admin_access',
                'token_version': 0,
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'iat': datetime.now(timezone.utc),
                'exp': datetime.now(timezone.utc) + timedelta(minutes=5),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )
        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = token

        denied = self.client.get(reverse('admin_user_list_create'))
        self.assertEqual(denied.status_code, 403)

        profile = self.client.get(reverse('admin_profile'))
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.data['admin_role'], 'product_manager')

        verified = self.client.get(reverse('admin_verify_token'))
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(verified.data['admin_role'], 'product_manager')

        role_collection.find_one.side_effect = lambda query, *_: (
            {
                'id': 'admin_operator',
                'name': 'Admin operator',
                'permissions': ['admin_users'],
                'built_in': False,
            } if query.get('id') == 'admin_operator' else None
        )
        self.admin['admin_role'] = 'admin_operator'
        delegated_token = jwt.encode(
            {
                'username': 'store-admin',
                'role': 'admin',
                'token_type': 'admin_access',
                'token_version': 0,
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'iat': datetime.now(timezone.utc),
                'exp': datetime.now(timezone.utc) + timedelta(minutes=5),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )
        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = delegated_token
        role_list = self.client.get(reverse('admin_role_list_create'))
        self.assertEqual(role_list.status_code, 200)
        permission_list = self.client.get(reverse('admin_permissions'))
        self.assertEqual(permission_list.status_code, 403)


class CreateMongoAdminCommandTests(TestCase):
    @patch('apps.admin_auth.management.commands.create_mongo_admin.get_admin_collection')
    @patch('apps.admin_auth.management.commands.create_mongo_admin.getpass.getpass')
    def test_command_prompts_for_password_and_stores_only_bcrypt_hash(
        self,
        get_password,
        get_collection,
    ):
        collection = Mock()
        collection.aggregate.return_value = []
        collection.find_one.return_value = None
        get_collection.return_value = collection
        get_password.side_effect = ['Strong admin password 2026!', 'Strong admin password 2026!']
        output = StringIO()

        call_command(
            'create_mongo_admin',
            username='new-admin',
            stdout=output,
        )

        stored = collection.insert_one.call_args.args[0]
        self.assertEqual(stored['role'], 'admin')
        self.assertEqual(stored['admin_role'], 'super_admin')
        self.assertTrue(bcrypt.checkpw(
            b'Strong admin password 2026!',
            stored['password'].encode(),
        ))
        self.assertNotIn('Strong admin password 2026!', output.getvalue())
        collection.create_index.assert_called_once_with(
            'username',
            unique=True,
            name='admin_username_unique',
        )

    @patch('apps.admin_auth.management.commands.create_mongo_admin.get_admin_collection')
    @patch('apps.admin_auth.management.commands.create_mongo_admin.getpass.getpass')
    def test_command_reports_duplicate_usernames_without_modifying_accounts(
        self,
        get_password,
        get_collection,
    ):
        collection = Mock()
        collection.aggregate.return_value = [{'_id': 'duplicate', 'count': 2}]
        get_collection.return_value = collection
        get_password.side_effect = ['Strong admin password 2026!', 'Strong admin password 2026!']

        with self.assertRaises(CommandError):
            call_command('create_mongo_admin', username='new-admin')

        collection.create_index.assert_not_called()
        collection.insert_one.assert_not_called()

    @patch('apps.admin_auth.management.commands.create_mongo_admin.get_admin_collection')
    @patch('apps.admin_auth.management.commands.create_mongo_admin.getpass.getpass')
    def test_command_rejects_mismatched_passwords_before_mongo_access(
        self,
        get_password,
        get_collection,
    ):
        get_password.side_effect = ['Strong admin password 2026!', 'different password']

        with self.assertRaises(CommandError):
            call_command('create_mongo_admin', username='new-admin')

        get_collection.assert_not_called()


class _InMemoryAdminCollection:
    def __init__(self, docs):
        self.docs = list(docs)

    def find_one(self, query):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return doc
        return None

    def count_documents(self, query):
        return len(self.docs)

    def find(self, query):
        col = self

        class _Cursor:
            def sort(self, *args, **kwargs):
                return self

            def skip(self, n):
                return self

            def limit(self, n):
                return self

            def __iter__(self):
                return iter(col.docs)

        return _Cursor()

    def update_one(self, query, update):
        doc = self.find_one(query)
        if not doc:
            return Mock(matched_count=0)
        for k, v in update.get('$set', {}).items():
            doc[k] = v
        for k, v in update.get('$inc', {}).items():
            doc[k] = doc.get(k, 0) + v
        return Mock(matched_count=1)


class AdminUserManagementTests(TestCase):
    def setUp(self):
        cache.clear()
        self.api_client = APIClient()
    def _cookie_for(self, username='rootadmin', token_version=1):
        return jwt.encode(
            {
                'username': username,
                'role': 'admin',
                'token_type': 'admin_access',
                'token_version': token_version,
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'exp': datetime.now(timezone.utc) + timedelta(minutes=15),
                'iat': datetime.now(timezone.utc),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )

    def test_create_admin_user_hashes_password_and_returns_json_safe_payload(self):
        from bson import ObjectId

        admins_collection = _InMemoryAdminCollection([
            {
                '_id': ObjectId(),
                'username': 'rootadmin',
                'password': 'x',
                'role': 'admin',
                'admin_role': 'super_admin',
                'is_active': True,
                'token_version': 1,
            },
        ])
        logs_collection = Mock()

        def insert_with_object_id(doc):
            doc['_id'] = ObjectId()
            return doc

        admins_collection.insert_one = Mock(side_effect=insert_with_object_id)

        with (
            patch('apps.admin_auth.permissions.get_admin_collection', return_value=admins_collection),
            patch('apps.admin_auth.admin_user_views.get_admin_collection', return_value=admins_collection),
            patch('apps.admin_auth.admin_user_views.get_admin_logs_collection', return_value=logs_collection),
            patch('apps.admin_auth.admin_user_views.get_role', return_value={'id': 'product_manager', 'name': 'Product Manager', 'permissions': ['products']}),
            patch('apps.admin_auth.permissions.get_role', return_value={'id': 'super_admin', 'name': 'Super Admin', 'permissions': ['admin_users']}),
        ):
            self.api_client.cookies['peekpage_admin_access'] = self._cookie_for()
            csrf_token = self.api_client.get('/api/admin-portal/csrf/').json()['csrfToken']
            response = self.api_client.post(
                '/api/admin-portal/admin-users/',
                data={
                    'username': 'NewStaff',
                    'password': 'StaffPassword2026!',
                    'full_name': 'Staff Member',
                    'email': 'staff@example.com',
                    'admin_role': 'product_manager',
                },
                format='json',
                HTTP_X_CSRFTOKEN=csrf_token,
            )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['admin_user']['username'], 'newstaff')
        self.assertNotIn('_id', data['admin_user'])
        self.assertNotIn('password', data['admin_user'])
        inserted_doc = admins_collection.insert_one.call_args[0][0]
        self.assertTrue(bcrypt.checkpw(b'StaffPassword2026!', inserted_doc['password'].encode('utf-8')))

    def test_list_update_reset_password_and_deactivate_admin_user(self):
        admins_collection = _InMemoryAdminCollection([
            {
                '_id': 'root-1',
                'username': 'rootadmin',
                'password': 'x',
                'role': 'admin',
                'admin_role': 'super_admin',
                'is_active': True,
                'token_version': 1,
            },
            {
                '_id': 'staff-1',
                'username': 'staff1',
                'password': 'x',
                'role': 'admin',
                'admin_role': 'product_manager',
                'full_name': 'Staff One',
                'email': 'staff1@example.com',
                'is_active': True,
                'token_version': 0,
            },
        ])
        logs_collection = Mock()

        with (
            patch('apps.admin_auth.permissions.get_admin_collection', return_value=admins_collection),
            patch('apps.admin_auth.admin_user_views.get_admin_collection', return_value=admins_collection),
            patch('apps.admin_auth.admin_user_views.get_admin_logs_collection', return_value=logs_collection),
            patch('apps.admin_auth.admin_user_views.get_role', return_value={'id': 'order_manager', 'name': 'Order Manager', 'permissions': ['orders']}),
            patch('apps.admin_auth.permissions.get_role', return_value={'id': 'super_admin', 'name': 'Super Admin', 'permissions': ['admin_users']}),
        ):
            self.api_client.cookies['peekpage_admin_access'] = self._cookie_for()
            csrf_token = self.api_client.get('/api/admin-portal/csrf/').json()['csrfToken']

            list_resp = self.api_client.get('/api/admin-portal/admin-users/')
            self.assertEqual(list_resp.status_code, 200)
            self.assertEqual(list_resp.json()['count'], 2)

            patch_resp = self.api_client.patch(
                '/api/admin-portal/admin-users/staff1/',
                data={'full_name': 'Updated Staff', 'admin_role': 'order_manager'},
                format='json',
                HTTP_X_CSRFTOKEN=csrf_token,
            )
            self.assertEqual(patch_resp.status_code, 200)
            self.assertEqual(admins_collection.find_one({'username': 'staff1'})['admin_role'], 'order_manager')

            pw_resp = self.api_client.patch(
                '/api/admin-portal/admin-users/staff1/password/',
                data={'new_password': 'NewStaffPassword2026!'},
                format='json',
                HTTP_X_CSRFTOKEN=csrf_token,
            )
            self.assertEqual(pw_resp.status_code, 200)
            staff_doc = admins_collection.find_one({'username': 'staff1'})
            self.assertTrue(bcrypt.checkpw(b'NewStaffPassword2026!', staff_doc['password'].encode('utf-8')))

            del_resp = self.api_client.delete(
                '/api/admin-portal/admin-users/staff1/',
                HTTP_X_CSRFTOKEN=csrf_token,
            )
            self.assertEqual(del_resp.status_code, 200)
            self.assertFalse(admins_collection.find_one({'username': 'staff1'})['is_active'])

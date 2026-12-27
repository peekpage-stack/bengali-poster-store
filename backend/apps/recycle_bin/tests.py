from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.orders.models import Order
from apps.payments.models import PaymentMethod, PaymentTransaction
from apps.products.models import Category, Collection, CollectionItem, Poster
from apps.promotions.models import Coupon
from apps.recycle_bin.models import RecycleBinEntry
from apps.site_content.models import Announcement, PromotionalBanner

User = get_user_model()

ADMIN_USER = {'_id': 'admin-test-1', 'username': 'testadmin', 'admin_role': 'super_admin', 'permissions': ['orders', 'products', 'customers', 'promotions', 'content', 'reports']}


class RecycleBinTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.cat = Category.objects.create(name_en='Cinema', name_bn='সিনেমা', slug='cinema-rb')
        self.poster = Poster.objects.create(
            title='Pather Panchali Poster',
            base_price=Decimal('299.00'),
            category='Cinema',
            category_fk=self.cat,
            stock=10,
            is_active=True,
        )
        self.poster.categories.add(self.cat)
        self.collection = Collection.objects.create(
            name_en='Ray Classics Bundle',
            name_bn='রায় ক্লাসিক্স',
            slug='ray-classics-rb',
            is_bundle=True,
            bundle_price=Decimal('499.00'),
        )
        CollectionItem.objects.create(collection=self.collection, poster=self.poster, display_order=0)
        self.customer = User.objects.create_user(
            email='rb-customer@example.com',
            password='SafePassword123!',
            full_name='Test Customer',
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name='Test Customer',
            phone='9876543210',
            address='10 Test Street',
            city='Kolkata',
            state='West Bengal',
            pincode='700001',
            total_amount=Decimal('299.00'),
            status='CANCELLED',
        )
        self.coupon = Coupon.objects.create(
            code='RBSAVE10',
            discount_type='FIXED',
            discount_value=Decimal('50.00'),
            min_order_amount=Decimal('100.00'),
            start_date=timezone.now() - timedelta(days=1),
            expiry_date=timezone.now() + timedelta(days=30),
        )
        self.announcement = Announcement.objects.create(
            title='RB Notice',
            content='Testing recycle bin notice',
        )
        self.banner = PromotionalBanner.objects.create(
            title='RB Banner',
            promo_text='Save 10% today',
        )

    def _auth_patch(self):
        def fake_has_perm(self_perm, request, view):
            request.admin_user = ADMIN_USER
            return True
        return patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', fake_has_perm)

    def test_unauthenticated_rejected(self):
        res = self.client.get('/api/admin-portal/recycle-bin/')
        self.assertIn(res.status_code, (401, 403))

    def test_product_delete_and_restore(self):
        with self._auth_patch():
            del_res = self.client.delete(f'/api/products/manage/{self.poster.id}/')
            self.assertEqual(del_res.status_code, 200)
            self.assertNotIn('undo', del_res.data)
            self.poster.refresh_from_db()
            self.assertTrue(self.poster.is_archived)
            entry = RecycleBinEntry.objects.get(item_type='PRODUCT', original_id=str(self.poster.id))

            restore_res = self.client.post(f'/api/admin-portal/recycle-bin/{entry.id}/restore/')
            self.assertEqual(restore_res.status_code, 200)
            self.poster.refresh_from_db()
            self.assertFalse(self.poster.is_archived)
            self.assertTrue(self.poster.is_active)
            self.assertFalse(RecycleBinEntry.objects.filter(pk=entry.id).exists())

    def test_category_delete_preserves_products_and_restores(self):
        with self._auth_patch():
            res = self.client.delete(f'/api/admin-portal/categories/{self.cat.id}/')
            self.assertEqual(res.status_code, 200)
            self.assertTrue(Poster.objects.filter(pk=self.poster.id).exists())
            entry = RecycleBinEntry.objects.get(item_type='CATEGORY', original_id=str(self.cat.id))

            restore = self.client.post(f'/api/admin-portal/recycle-bin/{entry.id}/restore/')
            self.assertEqual(restore.status_code, 200)
            self.assertTrue(Category.objects.filter(slug='cinema-rb').exists())

    def test_order_delete_immediate_no_timer_and_protects_paid_order(self):
        PaymentTransaction.objects.create(
            order=self.order,
            transaction_id='TXN-RB-PAID-001',
            payment_method=PaymentMethod.UPI,
            amount=Decimal('299.00'),
            status='SUCCESS',
        )
        with self._auth_patch():
            del_res = self.client.delete(f'/api/admin-portal/orders/{self.order.id}/delete/')
            self.assertEqual(del_res.status_code, 200)
            self.order.refresh_from_db()
            self.assertTrue(self.order.is_deleted)
            self.assertIsNone(self.order.deletion_scheduled_for)

            pending_res = self.client.get('/api/admin-portal/orders/pending-deletions/')
            self.assertEqual(pending_res.status_code, 200)
            self.assertEqual(pending_res.data['results'], [])

            entry = RecycleBinEntry.objects.get(item_type='ORDER', original_id=str(self.order.id))
            perm_res = self.client.delete(f'/api/admin-portal/recycle-bin/{entry.id}/permanent-delete/')
            self.assertEqual(perm_res.status_code, 409)
            self.assertTrue(Order.objects.filter(pk=self.order.id).exists())
            self.assertTrue(PaymentTransaction.objects.filter(transaction_id='TXN-RB-PAID-001').exists())

    def test_customer_with_orders_cannot_be_physically_deleted(self):
        with self._auth_patch():
            del_res = self.client.delete(f'/api/admin-portal/customers/{self.customer.id}/')
            self.assertEqual(del_res.status_code, 200)
            entry = RecycleBinEntry.objects.get(item_type='CUSTOMER', original_id=str(self.customer.id))
            perm_res = self.client.delete(f'/api/admin-portal/recycle-bin/{entry.id}/permanent-delete/')
            self.assertEqual(perm_res.status_code, 409)
            self.assertTrue(User.objects.filter(pk=self.customer.id).exists())

    def test_coupon_announcement_banner_and_collection_recycle_restore(self):
        with self._auth_patch():
            self.assertEqual(self.client.delete(f'/api/admin-portal/coupons/{self.coupon.id}/').status_code, 200)
            self.assertEqual(self.client.delete(f'/api/admin-portal/site-content/announcements/{self.announcement.id}/').status_code, 200)
            self.assertEqual(self.client.delete(f'/api/admin-portal/site-content/promotional-banners/{self.banner.id}/').status_code, 200)
            self.assertEqual(self.client.delete(f'/api/admin-portal/collections/{self.collection.id}/').status_code, 200)

            ids = list(RecycleBinEntry.objects.values_list('id', flat=True))
            self.assertEqual(len(ids), 4)
            bulk_res = self.client.post('/api/admin-portal/recycle-bin/bulk-restore/', {'ids': ids}, format='json')
            self.assertEqual(bulk_res.status_code, 200)
            self.assertEqual(bulk_res.data['succeeded'], 4)
            self.assertTrue(Coupon.objects.filter(code='RBSAVE10').exists())
            self.assertTrue(Announcement.objects.filter(title='RB Notice').exists())
            self.assertTrue(PromotionalBanner.objects.filter(title='RB Banner').exists())
            self.assertTrue(Collection.objects.filter(slug='ray-classics-rb').exists())

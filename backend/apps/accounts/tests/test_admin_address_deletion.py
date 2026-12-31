from decimal import Decimal
from unittest.mock import Mock, patch

from django.test import TestCase
from rest_framework.test import APIRequestFactory

from apps.accounts.admin_views import CustomerAddressDeleteView
from apps.accounts.models import CustomerAddress, User
from apps.accounts.serializers import AdminCustomerDetailSerializer
from apps.orders.models import Order, OrderShippingAddressSnapshot


class AdminCustomerAddressDeletionTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.customer = User.objects.create_user(
            email='addr-customer@example.com',
            phone='9876500001',
            password='StrongPassword!123',
        )
        self.other_customer = User.objects.create_user(
            email='other-customer@example.com',
            phone='9876500002',
            password='StrongPassword!123',
        )
        self.addr_default = CustomerAddress.objects.create(
            user=self.customer,
            full_name='Arup Sen',
            phone='9876500001',
            street_area='12 College Street',
            city='Kolkata',
            state='West Bengal',
            pincode='700073',
            address_type='HOME',
            is_default=True,
        )
        self.addr_second = CustomerAddress.objects.create(
            user=self.customer,
            full_name='Arup Sen (Office)',
            phone='9876500001',
            street_area='45 Salt Lake Sector V',
            city='Kolkata',
            state='West Bengal',
            pincode='700091',
            address_type='WORK',
            is_default=False,
        )
        self.other_addr = CustomerAddress.objects.create(
            user=self.other_customer,
            full_name='Other Buyer',
            phone='9876500002',
            street_area='99 Park Street',
            city='Kolkata',
            state='West Bengal',
            pincode='700016',
            address_type='HOME',
            is_default=True,
        )

    def _delete_via_admin(self, customer_id, address_id):
        req = self.factory.delete(f'/api/admin-portal/customers/{customer_id}/addresses/{address_id}/')
        req.admin_user = {'_id': 'adm-1', 'username': 'addr-admin', 'role': 'superadmin'}
        audit_col = Mock()
        with patch.object(CustomerAddressDeleteView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection', return_value=audit_col):
            resp = CustomerAddressDeleteView.as_view()(req, pk=customer_id, address_id=address_id)
        return resp, audit_col

    def _create_order(self, status, source_addr):
        order = Order.objects.create(
            user=self.customer,
            full_name=source_addr.full_name,
            phone=source_addr.phone,
            address=source_addr.format_full_address(),
            city=source_addr.city,
            state=source_addr.state,
            pincode=source_addr.pincode,
            source_address_id=source_addr.id,
            total_amount=Decimal('268.00'),
            shipping_charge=Decimal('69.00'),
            status=status,
            payment_method='COD',
        )
        OrderShippingAddressSnapshot.objects.create(
            order=order,
            source_address_id=source_addr.id,
            full_name=source_addr.full_name,
            phone=source_addr.phone,
            street_area=source_addr.street_area,
            city=source_addr.city,
            state=source_addr.state,
            pincode=source_addr.pincode,
        )
        return order

    def test_delete_address_with_completed_order_preserves_order_and_snapshot(self):
        order = self._create_order('DELIVERED', self.addr_second)
        orig_addr = order.address

        resp, audit_col = self._delete_via_admin(self.customer.id, self.addr_second.id)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(CustomerAddress.objects.filter(pk=self.addr_second.id).exists())

        # Historical order & snapshot MUST stay intact
        order.refresh_from_db()
        self.assertEqual(order.address, orig_addr)
        snap = OrderShippingAddressSnapshot.objects.get(order=order)
        self.assertEqual(snap.street_area, '45 Salt Lake Sector V')
        self.assertEqual(snap.pincode, '700091')

        # Audit log written
        audit_doc = audit_col.insert_one.call_args.args[0]
        self.assertEqual(audit_doc['action'], 'CUSTOMER_ADDRESS_DELETED')
        self.assertEqual(audit_doc['customer_id'], self.customer.id)
        self.assertEqual(audit_doc['address_id'], self.addr_second.id)
        self.assertEqual(audit_doc['completed_orders_count'], 1)

    def test_delete_default_address_promotes_remaining_address(self):
        resp, _ = self._delete_via_admin(self.customer.id, self.addr_default.id)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['was_default'])
        self.assertEqual(resp.data['new_default_address_id'], self.addr_second.id)
        self.addr_second.refresh_from_db()
        self.assertTrue(self.addr_second.is_default)

        # Deleting the last remaining address leaves 0 saved addresses safely
        resp2, _ = self._delete_via_admin(self.customer.id, self.addr_second.id)
        self.assertEqual(resp2.status_code, 200)
        self.assertIsNone(resp2.data['new_default_address_id'])
        self.assertEqual(CustomerAddress.objects.filter(user=self.customer).count(), 0)

    def test_ongoing_order_blocks_address_deletion(self):
        for ongoing_status in ('PENDING', 'PROCESSING', 'PACKED', 'SHIPPED'):
            order = self._create_order(ongoing_status, self.addr_second)
            resp, _ = self._delete_via_admin(self.customer.id, self.addr_second.id)
            self.assertEqual(resp.status_code, 409, f'Expected 409 for status {ongoing_status}')
            self.assertEqual(resp.data['code'], 'address_in_use_by_ongoing_order')
            self.assertTrue(CustomerAddress.objects.filter(pk=self.addr_second.id).exists())
            order.delete()

    def test_cross_customer_address_deletion_rejected(self):
        resp, _ = self._delete_via_admin(self.customer.id, self.other_addr.id)
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(CustomerAddress.objects.filter(pk=self.other_addr.id).exists())

    def test_detail_serializer_reports_saved_addresses_and_eligibility(self):
        self._create_order('DELIVERED', self.addr_default)
        self._create_order('SHIPPED', self.addr_second)
        data = AdminCustomerDetailSerializer(self.customer).data
        by_id = {a['id']: a for a in data['saved_addresses']}
        self.assertTrue(by_id[self.addr_default.id]['can_delete'])
        self.assertEqual(by_id[self.addr_default.id]['completed_orders_count'], 1)
        self.assertEqual(by_id[self.addr_default.id]['ongoing_orders_count'], 0)
        self.assertFalse(by_id[self.addr_second.id]['can_delete'])
        self.assertEqual(by_id[self.addr_second.id]['ongoing_orders_count'], 1)

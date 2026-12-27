from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from io import BytesIO
from PIL import Image

from apps.accounts.models import CustomerAddress, MAX_SAVED_ADDRESSES_PER_CUSTOMER, User
from apps.orders.models import Order, OrderAddressChangeHistory, OrderShippingAddressSnapshot
from apps.products.models import (
    Category,
    Collection,
    CollectionItem,
    GlobalPricingProfile,
    GlobalPricingSize,
    Poster,
    PosterSizePricing,
    ProductCustomPricingOption,
    ProductMaterial,
)
from apps.products.pricing_profiles_service import (
    ProfilePricingError,
    build_poster_purchase_options,
    compute_framed_price,
    create_pricing_profile,
    duplicate_pricing_profile,
    ensure_default_profile_seeded,
    resolve_single_line_price,
)


def make_test_image(name='test.png'):
    buf = BytesIO()
    Image.new('RGB', (40, 60), color=(194, 101, 42)).save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type='image/png')


class ExtendedPricingAndAddressTests(TestCase):
    def setUp(self):
        self.profile = ensure_default_profile_seeded()
        self.mat_matte, _ = ProductMaterial.objects.get_or_create(name='Test Matte 300GSM')
        self.cat_dynamic = Category.objects.create(
            name_en='Bengali Folk Art',
            name_bn='লোকশিল্প',
            slug='bengali-folk-art',
            is_active=True,
        )
        self.poster = Poster.objects.create(
            title='Pather Panchali Test',
            bengali_title='পথের পাঁচালী',
            category='Bengali Folk Art',
            category_fk=self.cat_dynamic,
            base_price=Decimal('69.00'),
            stock=25,
            image=make_test_image('p1.png'),
            pricing_profile=self.profile,
            allow_framed=True,
            allow_unframed=True,
            is_active=True,
            is_featured=True,
            is_trending=True,
            is_limited_edition=True,
            is_on_sale=True,
            custom_badges=['Artist Signed'],
        )
        self.poster.categories.add(self.cat_dynamic)
        self.poster.materials.add(self.mat_matte)
        PosterSizePricing.objects.create(poster=self.poster, size='A5', base_price=Decimal('59.00'), is_enabled=True)
        PosterSizePricing.objects.create(poster=self.poster, size='A4', base_price=Decimal('69.00'), is_enabled=True)
        PosterSizePricing.objects.create(poster=self.poster, size='A3', base_price=Decimal('149.00'), is_enabled=True)

        self.customer = User.objects.create_user(
            email='buyer@example.com',
            phone='9876543210',
            password='StrongPassword123!',
            full_name='Test Buyer',
        )
        self.other_customer = User.objects.create_user(
            email='other@example.com',
            phone='9876543211',
            password='StrongPassword123!',
            full_name='Other Buyer',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.customer)
        self.public_client = APIClient()

    def test_reference_frame_prices_and_modes(self):
        # Default seeded profile must have A5=299, A4=499, A3=999
        sizes = {s.size_code: s.frame_price for s in self.profile.sizes.all()}
        self.assertEqual(sizes['A5'], Decimal('299.00'))
        self.assertEqual(sizes['A4'], Decimal('499.00'))
        self.assertEqual(sizes['A3'], Decimal('999.00'))

        # Mode 1: ADDITIONAL (base + frame)
        final_add, comp_add = compute_framed_price(Decimal('69.00'), Decimal('499.00'), 'ADDITIONAL')
        self.assertEqual(final_add, Decimal('568.00'))
        self.assertEqual(comp_add, Decimal('499.00'))

        # Mode 2: TOTAL (frame price is complete framed price)
        final_tot, comp_tot = compute_framed_price(Decimal('69.00'), Decimal('499.00'), 'TOTAL')
        self.assertEqual(final_tot, Decimal('499.00'))
        self.assertEqual(comp_tot, Decimal('499.00'))

    def test_profile_duplication_and_isolation(self):
        fest = create_pricing_profile({'name': 'Festival Pricing'})
        copy = duplicate_pricing_profile(fest, new_name='Festival Copy')
        self.assertNotEqual(fest.id, copy.id)
        self.assertFalse(copy.is_default)

        # Updating copy size must not mutate source profile
        copy_a4 = copy.sizes.get(size_code='A4')
        copy_a4.frame_price = Decimal('799.00')
        copy_a4.save()
        self.assertEqual(fest.sizes.get(size_code='A4').frame_price, Decimal('499.00'))

    def test_collection_context_pricing_vs_normal_page(self):
        col = Collection.objects.create(
            name_en='Puja Special',
            name_bn='পুজো স্পেশাল',
            slug='puja-special',
            is_active=True,
        )
        CollectionItem.objects.create(
            collection=col,
            poster=self.poster,
            custom_unframed_price=Decimal('49.00'),
            custom_framed_price=Decimal('449.00'),
        )
        # Normal context uses profile pricing
        reg = resolve_single_line_price(self.poster, size='A4', is_framed=False)
        self.assertEqual(reg['unit_price'], Decimal('69.00'))
        self.assertNotEqual(reg['pricing_source'], 'COLLECTION')

        # Collection context applies collection override
        col_unframed = resolve_single_line_price(self.poster, size='A4', is_framed=False, collection_id=col.id)
        self.assertEqual(col_unframed['unit_price'], Decimal('49.00'))
        self.assertEqual(col_unframed['pricing_source'], 'COLLECTION')

        col_framed = resolve_single_line_price(self.poster, size='A4', is_framed=True, collection_id=col.id)
        self.assertEqual(col_framed['unit_price'], Decimal('449.00'))
        self.assertEqual(col_framed['pricing_source'], 'COLLECTION')

    def test_custom_option_overrides_profile(self):
        opt = ProductCustomPricingOption.objects.create(
            poster=self.poster,
            name='Collector Signed A4',
            size='A4',
            is_framed=True,
            price=Decimal('899.00'),
            is_active=True,
        )
        resolved = resolve_single_line_price(self.poster, size='A4', custom_option_id=opt.id)
        self.assertEqual(resolved['unit_price'], Decimal('899.00'))
        self.assertEqual(resolved['pricing_source'], 'CUSTOM_OPTION')
        self.assertEqual(resolved['custom_option_name'], 'Collector Signed A4')

    def test_dynamic_category_no_invalid_choice_and_badges(self):
        resp = self.public_client.get(f'/api/products/{self.poster.id}/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['category'], 'Bengali Folk Art')
        for label in ('Featured', 'Trending', 'Limited Edition', 'Sale', 'Artist Signed'):
            self.assertIn(label, data['badges'])
        self.assertTrue(any(m['name'] == 'Test Matte 300GSM' for m in data['material_details']))

    def test_hidden_product_excluded_from_public_and_collections(self):
        hidden = Poster.objects.create(
            title='Hidden Poster',
            category='Bengali Folk Art',
            base_price=Decimal('99.00'),
            stock=5,
            image=make_test_image('hidden.png'),
            is_active=False,
        )
        col = Collection.objects.create(name_en='Mix', slug='mix-col', is_active=True)
        CollectionItem.objects.create(collection=col, poster=self.poster)
        CollectionItem.objects.create(collection=col, poster=hidden)

        self.assertEqual(self.public_client.get(f'/api/products/{hidden.id}/').status_code, 404)
        col_resp = self.public_client.get('/api/products/public-collections/mix-col/')
        self.assertEqual(col_resp.status_code, 200)
        item_ids = [item['id'] for item in col_resp.json()['items']]
        self.assertIn(self.poster.id, item_ids)
        self.assertNotIn(hidden.id, item_ids)

    def test_customer_address_max_3_limit_and_duplicate_prevention(self):
        def make_payload(street, pin='700001'):
            return {
                'full_name': 'Test Buyer',
                'phone': '9876543210',
                'street_area': street,
                'city': 'Kolkata',
                'state': 'West Bengal',
                'pincode': pin,
                'address_type': 'HOME',
            }

        self.assertEqual(self.client.post('/api/auth/addresses/', make_payload('10 Park St'), format='json').status_code, 201)
        # Exact duplicate returns 200 without creating a 2nd record
        dup = self.client.post('/api/auth/addresses/', make_payload('10 Park St'), format='json')
        self.assertEqual(dup.status_code, 200)
        self.assertTrue(dup.json().get('already_exists'))
        self.assertEqual(CustomerAddress.objects.filter(user=self.customer).count(), 1)

        self.assertEqual(self.client.post('/api/auth/addresses/', make_payload('20 Camac St', '700016'), format='json').status_code, 201)
        self.assertEqual(self.client.post('/api/auth/addresses/', make_payload('30 Salt Lake', '700091'), format='json').status_code, 201)

        # 4th address MUST be rejected by backend
        fourth = self.client.post('/api/auth/addresses/', make_payload('40 Gariahat Rd', '700019'), format='json')
        self.assertEqual(fourth.status_code, 400)
        self.assertEqual(fourth.json().get('code'), 'max_addresses_reached')
        self.assertEqual(CustomerAddress.objects.filter(user=self.customer).count(), MAX_SAVED_ADDRESSES_PER_CUSTOMER)

        # IDOR protection: other customer cannot view/edit/delete
        addr = CustomerAddress.objects.filter(user=self.customer).first()
        other_client = APIClient()
        other_client.force_authenticate(self.other_customer)
        self.assertEqual(other_client.get(f'/api/auth/addresses/{addr.id}/').status_code, 404)
        self.assertEqual(other_client.delete(f'/api/auth/addresses/{addr.id}/').status_code, 404)

    def test_order_address_snapshot_immutable_for_customer(self):
        addr = CustomerAddress.objects.create(
            user=self.customer,
            full_name='Original Name',
            phone='9876543210',
            street_area='12 College Street',
            city='Kolkata',
            state='West Bengal',
            pincode='700073',
            address_type='HOME',
            is_default=True,
        )
        # Quote framed A4 poster (69 + 499 = 568 + 69 shipping = 637)
        preview = self.client.post('/api/orders/checkout/preview/', {
            'items': [{'poster_id': self.poster.id, 'size': 'A4', 'is_framed': True, 'quantity': 1}],
        }, format='json')
        self.assertEqual(preview.status_code, 200)
        total = preview.json()['total_amount']

        # Place order using saved_address_id
        create_resp = self.client.post(
            '/api/orders/checkout/',
            {
                'saved_address_id': addr.id,
                'expected_total': total,
                'terms_accepted': True,
                'items': [{'poster_id': self.poster.id, 'size': 'A4', 'is_framed': True, 'quantity': 1}],
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='test-idem-key-123456',
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.content)
        order_id = create_resp.json()['id']

        # Customer editing saved address must NOT change historical order
        self.client.patch(f'/api/auth/addresses/{addr.id}/', {'street_area': '99 New Road'}, format='json')
        order = Order.objects.get(pk=order_id)
        self.assertIn('12 College Street', order.address)
        self.assertEqual(order.shipping_snapshot.street_area, '12 College Street')

        # Customer deleting saved address must NOT delete or alter historical order
        self.client.delete(f'/api/auth/addresses/{addr.id}/')
        order.refresh_from_db()
        self.assertIn('12 College Street', order.address)

        # Customer attempting to PATCH order address must receive 403 Forbidden
        deny = self.client.patch(f'/api/orders/my-orders/{order_id}/', {'address': 'Hacked'}, format='json')
        self.assertEqual(deny.status_code, 403)

        # Admin editing shipping address succeeds and records OrderAddressChangeHistory
        from unittest.mock import patch
        from apps.orders.admin_views import AdminPortalOrderShippingAddressView
        from rest_framework.test import APIRequestFactory

        rf = APIRequestFactory()
        req = rf.patch(
            f'/api/admin-portal/orders/{order_id}/shipping-address/',
            {
                'full_name': 'Updated Recipient',
                'phone': '9876543210',
                'street_area': '55 Rashbehari Avenue',
                'city': 'Kolkata',
                'state': 'West Bengal',
                'pincode': '700029',
                'reason': 'Customer requested correction before dispatch',
            },
            format='json',
        )
        req.admin_user = {'_id': 'admin-test-id', 'username': 'admin_tester', 'role': 'super_admin'}
        with patch('apps.orders.admin_views._log_order_action', return_value=True):
            with patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', return_value=True):
                edit_resp = AdminPortalOrderShippingAddressView.as_view()(req, pk=order_id)
        self.assertEqual(edit_resp.status_code, 200, getattr(edit_resp, 'data', ''))
        order.refresh_from_db()
        self.assertIn('55 Rashbehari Avenue', order.address)
        self.assertEqual(order.shipping_snapshot.street_area, '55 Rashbehari Avenue')
        self.assertEqual(OrderAddressChangeHistory.objects.filter(order=order).count(), 1)
        hist = OrderAddressChangeHistory.objects.get(order=order)
        self.assertEqual(hist.changed_by, 'admin_tester')
        self.assertEqual(hist.previous_address['street_area'], '12 College Street')

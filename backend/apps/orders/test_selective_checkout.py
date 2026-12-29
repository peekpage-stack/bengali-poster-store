from decimal import Decimal
from unittest.mock import MagicMock, patch

import razorpay
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import CustomerAddress
from apps.orders.models import Order
from apps.products.models import Collection, CollectionItem, Poster

User = get_user_model()


@override_settings(
    RAZORPAY_KEY_ID="rzp_test_mockkey123",
    RAZORPAY_KEY_SECRET="mock_secret_xyz",
    RAZORPAY_WEBHOOK_SECRET="mock_webhook_secret_456",
)
class SelectiveAndBuyNowCheckoutTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="selective-buyer@example.com",
            password="StrongPassword123!",
            full_name="Ritwik Das",
        )
        self.other_user = User.objects.create_user(
            email="other-buyer@example.com",
            password="StrongPassword123!",
            full_name="Other Buyer",
        )
        self.other_address = CustomerAddress.objects.create(
            user=self.other_user,
            full_name="Other Buyer",
            phone="9876500001",
            street_area="99 Secret Lane",
            city="Kolkata",
            state="West Bengal",
            pincode="700001",
            address_type="HOME",
        )
        self.poster_a = Poster.objects.create(
            title="Poster A",
            bengali_title="পোস্টার এ",
            category="Classic Cinema",
            base_price=Decimal("59.00"),
            pricing_mode=Poster.PRICING_MODE_SPECIAL,
            stock=10,
            is_active=True,
        )
        self.poster_b = Poster.objects.create(
            title="Poster B",
            bengali_title="পোস্টার বি",
            category="Literature & Poetry",
            base_price=Decimal("99.00"),
            pricing_mode=Poster.PRICING_MODE_SPECIAL,
            stock=10,
            is_active=True,
        )
        self.oos_poster = Poster.objects.create(
            title="Sold Out Poster",
            bengali_title="শেষ",
            category="Vintage Kolkata",
            base_price=Decimal("120.00"),
            pricing_mode=Poster.PRICING_MODE_SPECIAL,
            stock=0,
            is_active=True,
        )

    def _item(self, poster_id, quantity=1, size="A4", is_framed=False, frame_type="None", mat_type="none"):
        return {
            "poster_id": poster_id,
            "size": size,
            "is_framed": is_framed,
            "frame_type": frame_type,
            "mat_type": mat_type,
            "quantity": quantity,
        }

    def _shipping_payload(self, items, expected_total, payment_method="COD", coupon_code="", saved_address_id=None):
        base = {
            "coupon_code": coupon_code,
            "payment_method": payment_method,
            "expected_total": expected_total,
            "terms_accepted": True,
            "items": items,
        }
        if saved_address_id is not None:
            base["saved_address_id"] = saved_address_id
            return base
        base.update(
            {
                "full_name": "Ritwik Das",
                "phone": "9876543210",
                "address": "12 Park Street",
                "city": "Kolkata",
                "state": "West Bengal",
                "pincode": "700016",
                "country": "India",
                "address_type": "HOME",
            }
        )
        return base

    def test_unauthenticated_checkout_requires_login(self):
        res_preview = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": [self._item(self.poster_a.id)], "coupon_code": ""},
            format="json",
        )
        self.assertIn(res_preview.status_code, (401, 403))

        res_create = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload([self._item(self.poster_a.id)], expected_total="128.00"),
            format="json",
            HTTP_IDEMPOTENCY_KEY="unauth-order-key-0001",
        )
        self.assertIn(res_create.status_code, (401, 403))

    def test_selective_subset_checkout_only_orders_and_deducts_selected_item(self):
        self.client.force_authenticate(user=self.user)
        selected_items = [self._item(self.poster_a.id, quantity=1)]

        preview_res = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": selected_items, "coupon_code": ""},
            format="json",
        )
        self.assertEqual(preview_res.status_code, 200)
        self.assertEqual(len(preview_res.data["items"]), 1)
        self.assertEqual(preview_res.data["items"][0]["poster_id"], self.poster_a.id)
        server_total = preview_res.data["total_amount"]

        # Spoofed expected_total must be rejected
        spoof_res = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload(selected_items, expected_total="1.00"),
            format="json",
            HTTP_IDEMPOTENCY_KEY="selective-spoof-key-0001",
        )
        self.assertEqual(spoof_res.status_code, 409)

        # Legitimate subset checkout succeeds and leaves Poster B untouched
        create_res = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload(selected_items, expected_total=server_total),
            format="json",
            HTTP_IDEMPOTENCY_KEY="selective-order-key-0001",
        )
        self.assertEqual(create_res.status_code, 201)
        order = Order.objects.get(id=create_res.data["id"])
        self.assertEqual(order.total_amount, Decimal(str(server_total)))
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.items.first().poster_id, self.poster_a.id)

        self.poster_a.refresh_from_db()
        self.poster_b.refresh_from_db()
        self.assertEqual(self.poster_a.stock, 9)
        self.assertEqual(self.poster_b.stock, 10)

    def test_coupon_and_shipping_calculated_server_side_for_subset(self):
        self.client.force_authenticate(user=self.user)
        items = [self._item(self.poster_a.id, quantity=2)]
        preview_res = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": items, "coupon_code": "BENGAL10"},
            format="json",
        )
        self.assertEqual(preview_res.status_code, 200)
        subtotal = Decimal(str(preview_res.data["subtotal"]))
        discount = Decimal(str(preview_res.data["discount"]))
        shipping = Decimal(str(preview_res.data["shipping_charge"]))
        total = Decimal(str(preview_res.data["total_amount"]))
        self.assertGreater(discount, Decimal("0.00"))
        self.assertEqual(total, subtotal - discount + shipping)

        # Invalid coupon rejected
        bad_coupon = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": items, "coupon_code": "FAKE999"},
            format="json",
        )
        self.assertEqual(bad_coupon.status_code, 400)

    def test_invalid_variants_quantities_stock_and_product_ids_rejected(self):
        self.client.force_authenticate(user=self.user)

        # Negative and zero quantities
        for bad_qty in (0, -3):
            res = self.client.post(
                "/api/orders/checkout/preview/",
                {"items": [self._item(self.poster_a.id, quantity=bad_qty)], "coupon_code": ""},
                format="json",
            )
            self.assertEqual(res.status_code, 400)

        # Out-of-stock poster
        res_oos = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": [self._item(self.oos_poster.id, quantity=1)], "coupon_code": ""},
            format="json",
        )
        self.assertEqual(res_oos.status_code, 409)

        # Non-existent product ID
        res_missing = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": [self._item(999999, quantity=1)], "coupon_code": ""},
            format="json",
        )
        self.assertEqual(res_missing.status_code, 404)

        # Unsupported mat variant
        res_mat = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": [self._item(self.poster_a.id, mat_type="gold_velvet")], "coupon_code": ""},
            format="json",
        )
        self.assertEqual(res_mat.status_code, 400)

    def test_customer_authorization_and_saved_address_isolation(self):
        self.client.force_authenticate(user=self.user)
        items = [self._item(self.poster_a.id, quantity=1)]
        preview_res = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": items, "coupon_code": ""},
            format="json",
        )
        self.assertEqual(preview_res.status_code, 200)

        # Cannot use another customer's saved address
        res_addr = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload(
                items,
                expected_total=preview_res.data["total_amount"],
                saved_address_id=self.other_address.id,
            ),
            format="json",
            HTTP_IDEMPOTENCY_KEY="cross-user-addr-0001",
        )
        self.assertEqual(res_addr.status_code, 404)

        # Create legitimate order for user
        res_ok = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload(items, expected_total=preview_res.data["total_amount"]),
            format="json",
            HTTP_IDEMPOTENCY_KEY="owner-order-key-0001",
        )
        self.assertEqual(res_ok.status_code, 201)
        order_id = res_ok.data["id"]

        # Other user cannot recover or pay for user's order
        self.client.force_authenticate(user=self.other_user)
        res_recover = self.client.get(
            "/api/orders/checkout/recover/",
            HTTP_IDEMPOTENCY_KEY="owner-order-key-0001",
        )
        self.assertEqual(res_recover.status_code, 404)

        res_rzp_other = self.client.post(
            "/api/payments/razorpay/create-order/",
            {"order_id": order_id},
            format="json",
        )
        self.assertEqual(res_rzp_other.status_code, 404)

    def test_idempotency_prevents_duplicate_orders_and_blocks_payment_method_swap(self):
        self.client.force_authenticate(user=self.user)
        items = [self._item(self.poster_a.id, quantity=1)]
        preview_res = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": items, "coupon_code": ""},
            format="json",
        )
        payload = self._shipping_payload(items, expected_total=preview_res.data["total_amount"], payment_method="COD")

        first = self.client.post(
            "/api/orders/checkout/",
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="dup-prevent-key-0001",
        )
        self.assertEqual(first.status_code, 201)

        # Exact replay returns 200 idempotent_replay and does not create another order or deduct stock again
        replay = self.client.post(
            "/api/orders/checkout/",
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="dup-prevent-key-0001",
        )
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.data.get("idempotent_replay"))
        self.assertEqual(Order.objects.filter(user=self.user).count(), 1)
        self.poster_a.refresh_from_db()
        self.assertEqual(self.poster_a.stock, 9)

        # Reusing same idempotency key with switched payment_method returns 409
        swapped = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload(items, expected_total=preview_res.data["total_amount"], payment_method="RAZORPAY"),
            format="json",
            HTTP_IDEMPOTENCY_KEY="dup-prevent-key-0001",
        )
        self.assertEqual(swapped.status_code, 409)

    def test_buy_now_razorpay_locks_amount_verifies_signature_and_rejects_bad_signature(self):
        self.client.force_authenticate(user=self.user)
        buy_now_items = [self._item(self.poster_b.id, quantity=2)]
        preview_res = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": buy_now_items, "coupon_code": ""},
            format="json",
        )
        self.assertEqual(preview_res.status_code, 200)
        server_total = Decimal(str(preview_res.data["total_amount"]))
        expected_paise = int(server_total * 100)

        create_res = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload(
                buy_now_items,
                expected_total=str(server_total),
                payment_method="RAZORPAY",
            ),
            format="json",
            HTTP_IDEMPOTENCY_KEY="buynow-order-key-0001",
        )
        self.assertEqual(create_res.status_code, 201)
        order_id = create_res.data["id"]

        mock_rzp = MagicMock()
        mock_rzp.order.create.return_value = {
            "id": "order_BUYNOW_001",
            "amount": expected_paise,
            "currency": "INR",
        }
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            rzp_res = self.client.post(
                "/api/payments/razorpay/create-order/",
                {"order_id": order_id, "amount": 100},  # spoofed amount ignored
                format="json",
            )
            # Second call reuses existing pending Razorpay order
            rzp_res_2 = self.client.post(
                "/api/payments/razorpay/create-order/",
                {"order_id": order_id},
                format="json",
            )
        self.assertEqual(rzp_res.status_code, 200)
        self.assertEqual(rzp_res.data["amount"], expected_paise)
        self.assertEqual(mock_rzp.order.create.call_count, 1)
        self.assertEqual(rzp_res_2.status_code, 200)
        self.assertTrue(rzp_res_2.data.get("reused"))

        # Failed signature leaves order PENDING (not falsely paid)
        mock_rzp.utility.verify_payment_signature.side_effect = razorpay.errors.SignatureVerificationError("bad sig")
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            bad_verify = self.client.post(
                "/api/payments/razorpay/verify/",
                {
                    "order_id": order_id,
                    "razorpay_payment_id": "pay_BAD_001",
                    "razorpay_signature": "bad_sig",
                },
                format="json",
            )
        self.assertEqual(bad_verify.status_code, 400)
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.payment_status, "PENDING")

        # Valid signature marks order PAID
        mock_rzp.utility.verify_payment_signature.side_effect = None
        mock_rzp.utility.verify_payment_signature.return_value = True
        mock_rzp.payment.fetch.return_value = {"status": "captured", "amount": expected_paise}
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            good_verify = self.client.post(
                "/api/payments/razorpay/verify/",
                {
                    "order_id": order_id,
                    "razorpay_payment_id": "pay_GOOD_001",
                    "razorpay_signature": "good_sig",
                },
                format="json",
            )
        self.assertEqual(good_verify.status_code, 200)
        self.assertEqual(good_verify.data["status"], "paid")
        order.refresh_from_db()
        self.assertEqual(order.payment_status, "PAID")
        self.assertEqual(order.razorpay_payment_id, "pay_GOOD_001")

    def test_collection_bundle_buy_now_locks_price_and_isolates_unrelated_stock(self):
        self.client.force_authenticate(user=self.user)
        col = Collection.objects.create(
            name_en="Ray Essentials",
            slug="ray-essentials-test",
            is_bundle=True,
            is_active=True,
            bundle_price=Decimal("129.00"),
            allow_unframed=True,
            allow_framed=True,
        )
        CollectionItem.objects.create(collection=col, poster=self.poster_a, display_order=0)
        CollectionItem.objects.create(collection=col, poster=self.poster_b, display_order=1)

        unrelated = Poster.objects.create(
            title="Unrelated Cart Poster",
            bengali_title="অন্য",
            category="Vintage Kolkata",
            base_price=Decimal("75.00"),
            pricing_mode=Poster.PRICING_MODE_SPECIAL,
            stock=10,
            is_active=True,
        )

        bundle_items = [
            {
                "poster_id": None,
                "bundle_collection_id": col.id,
                "is_bundle": True,
                "size": "A4",
                "is_framed": False,
                "frame_type": "None",
                "mat_type": "none",
                "quantity": 1,
            }
        ]
        preview_res = self.client.post(
            "/api/orders/checkout/preview/",
            {"items": bundle_items, "coupon_code": ""},
            format="json",
        )
        self.assertEqual(preview_res.status_code, 200)
        server_total = Decimal(str(preview_res.data["total_amount"]))
        expected_paise = int(server_total * 100)
        self.assertEqual(Decimal(str(preview_res.data["bundle_subtotal"])), Decimal("129.00"))

        create_res = self.client.post(
            "/api/orders/checkout/",
            self._shipping_payload(
                bundle_items,
                expected_total=str(server_total),
                payment_method="RAZORPAY",
            ),
            format="json",
            HTTP_IDEMPOTENCY_KEY="col-bundle-buynow-0001",
        )
        self.assertEqual(create_res.status_code, 201)
        order_id = create_res.data["id"]

        # Both bundle posters deducted by 1; unrelated cart poster untouched
        self.poster_a.refresh_from_db()
        self.poster_b.refresh_from_db()
        unrelated.refresh_from_db()
        self.assertEqual(self.poster_a.stock, 9)
        self.assertEqual(self.poster_b.stock, 9)
        self.assertEqual(unrelated.stock, 10)

        mock_rzp = MagicMock()
        mock_rzp.order.create.return_value = {
            "id": "order_BUNDLE_BUYNOW_001",
            "amount": expected_paise,
            "currency": "INR",
        }
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            rzp_res = self.client.post(
                "/api/payments/razorpay/create-order/",
                {"order_id": order_id, "amount": 50},  # spoofed amount ignored
                format="json",
            )
        self.assertEqual(rzp_res.status_code, 200)
        self.assertEqual(rzp_res.data["amount"], expected_paise)
        self.assertEqual(mock_rzp.order.create.call_args[0][0]["amount"], expected_paise)


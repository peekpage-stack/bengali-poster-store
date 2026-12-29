import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.orders.models import Order
from apps.payments.models import PaymentSettings, PaymentTransaction, RazorpayWebhookEvent

User = get_user_model()
ADMIN_USER = {"_id": "adm-pay-1", "username": "payadmin", "admin_role": "super_admin", "permissions": ["accounting"]}


@override_settings(
    RAZORPAY_KEY_ID="rzp_test_mockkey123",
    RAZORPAY_KEY_SECRET="mock_secret_xyz",
    RAZORPAY_WEBHOOK_SECRET="mock_webhook_secret_456",
)
class FullPaymentSystemTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user_a = User.objects.create_user(email="buyer-a@example.com", password="SafePassword123!", full_name="Buyer A")
        self.user_b = User.objects.create_user(email="buyer-b@example.com", password="SafePassword123!", full_name="Buyer B")
        self.order_a = Order.objects.create(
            user=self.user_a, full_name="Buyer A", phone="9876543210", address="1 Park St",
            city="Kolkata", state="West Bengal", pincode="700016", total_amount=Decimal("599.00"),
            payment_method="RAZORPAY", payment_status="PENDING", status="PENDING",
        )
        self.cod_order = Order.objects.create(
            user=self.user_a, full_name="Buyer A", phone="9876543210", address="1 Park St",
            city="Kolkata", state="West Bengal", pincode="700016", total_amount=Decimal("299.00"),
            payment_method="COD", payment_status="PENDING", status="DELIVERED",
        )
        self.cod_txn = PaymentTransaction.objects.create(
            order=self.cod_order, transaction_id=f"COD-{self.cod_order.order_number}",
            payment_method="COD", payment_gateway="COD", amount=Decimal("299.00"), status="PENDING",
        )

    def _admin_patch(self):
        def fake_perm(self_perm, request, view):
            request.admin_user = ADMIN_USER
            return True
        return patch("apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission", fake_perm)

    def test_payment_configuration_public_and_admin_toggle(self):
        pub = self.client.get("/api/payments/configuration/")
        self.assertEqual(pub.status_code, 200)
        self.assertTrue(pub.data["cod_enabled"])
        self.assertTrue(pub.data["prepaid_enabled"])
        self.assertNotIn("secret", json.dumps(pub.data).lower())

        # Non-admin cannot modify settings
        denied = self.client.patch("/api/admin-portal/payment-settings/", {"cod_enabled": False}, format="json")
        self.assertIn(denied.status_code, (401, 403))

        with self._admin_patch():
            upd = self.client.patch(
                "/api/admin-portal/payment-settings/",
                {"cod_enabled": False, "prepaid_enabled": True},
                format="json",
            )
            self.assertEqual(upd.status_code, 200)
            self.assertFalse(upd.data["cod_enabled"])

        # Existing COD order stays untouched
        self.cod_order.refresh_from_db()
        self.assertEqual(self.cod_order.payment_method, "COD")
        self.assertEqual(self.cod_order.payment_status, "PENDING")

    def test_disabled_prepaid_blocks_create_order(self):
        cfg = PaymentSettings.get_settings()
        cfg.prepaid_enabled = False
        cfg.save(update_fields=["prepaid_enabled"])
        self.client.force_authenticate(user=self.user_a)
        res = self.client.post("/api/payments/razorpay/create-order/", {"order_id": self.order_a.id}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_verify_handles_authorized_not_captured_and_amount_mismatch(self):
        self.order_a.razorpay_order_id = "order_AUTH_1"
        self.order_a.save(update_fields=["razorpay_order_id"])
        self.client.force_authenticate(user=self.user_a)

        # Authorized-only payment MUST NOT be marked PAID
        mock_auth = MagicMock()
        mock_auth.utility.verify_payment_signature.return_value = True
        mock_auth.payment.fetch.return_value = {"status": "authorized", "amount": 59900}
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_auth):
            res = self.client.post("/api/payments/razorpay/verify/", {
                "order_id": self.order_a.id,
                "razorpay_payment_id": "pay_AUTH_1",
                "razorpay_signature": "sig_ok",
            }, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "authorized")
        self.order_a.refresh_from_db()
        self.assertEqual(self.order_a.payment_status, "AUTHORIZED")

        # Amount mismatch MUST be rejected with 400
        mock_mismatch = MagicMock()
        mock_mismatch.utility.verify_payment_signature.return_value = True
        mock_mismatch.payment.fetch.return_value = {"status": "captured", "amount": 100}
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_mismatch):
            res_bad = self.client.post("/api/payments/razorpay/verify/", {
                "order_id": self.order_a.id,
                "razorpay_payment_id": "pay_BAD_AMT",
                "razorpay_signature": "sig_ok",
            }, format="json")
        self.assertEqual(res_bad.status_code, 400)

    def test_webhook_idempotency_and_failed_authorized_captured_events(self):
        self.order_a.razorpay_order_id = "order_WH_FULL"
        self.order_a.save(update_fields=["razorpay_order_id"])
        mock_ok = MagicMock()
        mock_ok.utility.verify_webhook_signature.return_value = True

        # 1. payment.authorized -> AUTHORIZED (not PAID)
        auth_body = json.dumps({
            "event": "payment.authorized",
            "payload": {"payment": {"entity": {"id": "pay_WH_A", "order_id": "order_WH_FULL"}}},
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_ok):
            r1 = self.client.post("/api/payments/razorpay/webhook/", data=auth_body, content_type="application/json",
                                  HTTP_X_RAZORPAY_SIGNATURE="ok", HTTP_X_RAZORPAY_EVENT_ID="evt_001")
        self.assertEqual(r1.status_code, 200)
        self.order_a.refresh_from_db()
        self.assertEqual(self.order_a.payment_status, "AUTHORIZED")

        # 2. Duplicate event_id ignored
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_ok):
            r_dup = self.client.post("/api/payments/razorpay/webhook/", data=auth_body, content_type="application/json",
                                     HTTP_X_RAZORPAY_SIGNATURE="ok", HTTP_X_RAZORPAY_EVENT_ID="evt_001")
        self.assertEqual(r_dup.status_code, 200)
        self.assertEqual(r_dup.json()["status"], "duplicate_ignored")
        self.assertEqual(RazorpayWebhookEvent.objects.filter(event_id="evt_001").count(), 1)

        # 3. payment.captured -> PAID / CAPTURED
        cap_body = json.dumps({
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"id": "pay_WH_A", "order_id": "order_WH_FULL"}}},
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_ok):
            r2 = self.client.post("/api/payments/razorpay/webhook/", data=cap_body, content_type="application/json",
                                  HTTP_X_RAZORPAY_SIGNATURE="ok", HTTP_X_RAZORPAY_EVENT_ID="evt_002")
        self.assertEqual(r2.status_code, 200)
        self.order_a.refresh_from_db()
        self.assertEqual(self.order_a.payment_status, "PAID")

    def test_customer_payment_history_owner_isolation(self):
        self.client.force_authenticate(user=self.user_a)
        list_a = self.client.get("/api/orders/payments/")
        self.assertEqual(list_a.status_code, 200)
        self.assertEqual(len(list_a.data["results"]), 1)

        # Buyer B cannot list or inspect Buyer A's payment
        self.client.force_authenticate(user=self.user_b)
        list_b = self.client.get("/api/orders/payments/")
        self.assertEqual(len(list_b.data["results"]), 0)
        detail_b = self.client.get(f"/api/orders/payments/{self.cod_txn.id}/")
        self.assertEqual(detail_b.status_code, 404)

    def test_cod_mark_collected_keeps_fulfillment_separate_and_stats_csv_work(self):
        with self._admin_patch():
            stats = self.client.get("/api/admin-portal/payments/dashboard/")
            self.assertEqual(stats.status_code, 200)
            self.assertEqual(stats.data["cod_pending"]["count"], 1)
            self.assertEqual(stats.data["cod_pending"]["total"], 299.0)

            res = self.client.post(
                "/api/admin-portal/payments/cod/mark-collected/",
                {"payment_id": self.cod_txn.id},
                format="json",
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data["status"], "COLLECTED")
            self.cod_txn.refresh_from_db()
            self.cod_order.refresh_from_db()
            self.assertEqual(self.cod_txn.cod_collected_by, "payadmin")
            self.assertIsNotNone(self.cod_txn.cod_collected_at)
            # Fulfillment status stays DELIVERED, payment status is COLLECTED
            self.assertEqual(self.cod_order.status, "DELIVERED")
            self.assertEqual(self.cod_order.payment_status, "COLLECTED")

            csv_res = self.client.get("/api/admin-portal/payments/export/")
            self.assertEqual(csv_res.status_code, 200)
            self.assertIn("text/csv", csv_res["Content-Type"])
            self.assertIn(self.cod_order.order_number, csv_res.content.decode("utf-8"))

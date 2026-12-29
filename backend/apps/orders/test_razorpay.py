import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

import razorpay
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.orders.models import Order
from apps.payments.models import PaymentTransaction, RefundRequest

User = get_user_model()


@override_settings(
    RAZORPAY_KEY_ID="rzp_test_mockkey123",
    RAZORPAY_KEY_SECRET="mock_secret_xyz",
    RAZORPAY_WEBHOOK_SECRET="mock_webhook_secret_456",
)
class RazorpayCheckoutTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="rzp-buyer@example.com",
            password="StrongPassword123!",
            full_name="Arjun Roy",
        )
        self.other_user = User.objects.create_user(
            email="rzp-other@example.com",
            password="StrongPassword123!",
            full_name="Other Buyer",
        )
        self.order = Order.objects.create(
            user=self.user,
            full_name="Arjun Roy",
            phone="9876543210",
            address="42 College Street",
            city="Kolkata",
            state="West Bengal",
            pincode="700073",
            total_amount=Decimal("499.50"),
            payment_status="PENDING",
        )
        self.client.force_authenticate(user=self.user)

    def test_create_order_locks_db_amount_in_paise_and_saves_razorpay_order_id(self):
        mock_rzp = MagicMock()
        mock_rzp.order.create.return_value = {
            "id": "order_RZP_TEST_001",
            "amount": 49950,
            "currency": "INR",
        }
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            res = self.client.post(
                "/api/payments/razorpay/create-order/",
                {"order_id": self.order.id, "amount": 100},  # spoofed amount must be ignored
                format="json",
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["key"], "rzp_test_mockkey123")
        self.assertEqual(res.data["razorpay_order_id"], "order_RZP_TEST_001")
        self.assertEqual(res.data["amount"], 49950)
        self.assertEqual(res.data["currency"], "INR")
        self.assertEqual(res.data["order_number"], self.order.order_number)

        call_payload = mock_rzp.order.create.call_args[0][0]
        self.assertEqual(call_payload["amount"], 49950)
        self.assertEqual(call_payload["currency"], "INR")

        self.order.refresh_from_db()
        self.assertEqual(self.order.razorpay_order_id, "order_RZP_TEST_001")

    def test_create_order_missing_id_returns_400_and_unknown_or_other_user_returns_404(self):
        res_missing = self.client.post("/api/payments/razorpay/create-order/", {}, format="json")
        self.assertEqual(res_missing.status_code, 400)

        res_not_found = self.client.post("/api/payments/razorpay/create-order/", {"order_id": 999999}, format="json")
        self.assertEqual(res_not_found.status_code, 404)

        self.client.force_authenticate(user=self.other_user)
        res_other = self.client.post("/api/payments/razorpay/create-order/", {"order_id": self.order.id}, format="json")
        self.assertEqual(res_other.status_code, 404)

    def test_create_order_rejects_already_paid_order(self):
        self.order.payment_status = "PAID"
        self.order.save(update_fields=["payment_status"])
        res = self.client.post("/api/payments/razorpay/create-order/", {"order_id": self.order.id}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_verify_uses_db_razorpay_order_id_ignores_spoofed_order_id_and_is_idempotent(self):
        self.order.razorpay_order_id = "order_DB_TRUSTED_123"
        self.order.save(update_fields=["razorpay_order_id"])

        mock_rzp = MagicMock()
        mock_rzp.utility.verify_payment_signature.return_value = True

        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            res = self.client.post(
                "/api/payments/razorpay/verify/",
                {
                    "order_id": self.order.id,
                    "razorpay_order_id": "order_SPOOFED_999",
                    "razorpay_payment_id": "pay_TEST_777",
                    "razorpay_signature": "sig_valid_abc",
                },
                format="json",
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "paid")

        # Must pass DB razorpay_order_id, never the spoofed one
        verified_payload = mock_rzp.utility.verify_payment_signature.call_args[0][0]
        self.assertEqual(verified_payload["razorpay_order_id"], "order_DB_TRUSTED_123")
        self.assertEqual(verified_payload["razorpay_payment_id"], "pay_TEST_777")
        self.assertEqual(verified_payload["razorpay_signature"], "sig_valid_abc")

        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PAID")
        self.assertEqual(self.order.razorpay_payment_id, "pay_TEST_777")
        self.assertEqual(self.order.razorpay_signature, "sig_valid_abc")

        # Idempotent second call returns 200 already_paid without failing
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            res_dup = self.client.post(
                "/api/payments/razorpay/verify/",
                {
                    "order_id": self.order.id,
                    "razorpay_payment_id": "pay_TEST_777",
                    "razorpay_signature": "sig_valid_abc",
                },
                format="json",
            )
        self.assertEqual(res_dup.status_code, 200)
        self.assertEqual(res_dup.data["status"], "already_paid")

    def test_verify_rejects_invalid_signature_with_400(self):
        self.order.razorpay_order_id = "order_DB_TRUSTED_123"
        self.order.save(update_fields=["razorpay_order_id"])

        mock_rzp = MagicMock()
        mock_rzp.utility.verify_payment_signature.side_effect = (
            razorpay.errors.SignatureVerificationError("bad signature")
        )
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            res = self.client.post(
                "/api/payments/razorpay/verify/",
                {
                    "order_id": self.order.id,
                    "razorpay_payment_id": "pay_TEST_BAD",
                    "razorpay_signature": "sig_invalid",
                },
                format="json",
            )
        self.assertEqual(res.status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PENDING")

    def test_webhook_accepts_valid_order_paid_rejects_invalid_sig_and_skips_already_paid(self):
        self.order.razorpay_order_id = "order_WH_001"
        self.order.save(update_fields=["razorpay_order_id"])

        payload = json.dumps({
            "event": "order.paid",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_WH_001",
                        "order_id": "order_WH_001",
                    }
                }
            },
        })

        # Invalid signature -> 400, order remains PENDING
        mock_bad = MagicMock()
        mock_bad.utility.verify_webhook_signature.side_effect = (
            razorpay.errors.SignatureVerificationError("invalid webhook sig")
        )
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_bad):
            res_bad = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=payload,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="bad_sig",
            )
        self.assertEqual(res_bad.status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PENDING")

        # Valid signature -> 200, marks order PAID
        mock_ok = MagicMock()
        mock_ok.utility.verify_webhook_signature.return_value = True
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_ok):
            res_ok = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=payload,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
            )
        self.assertEqual(res_ok.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PAID")
        self.assertEqual(self.order.razorpay_payment_id, "pay_WH_001")

        # Second webhook delivery skips already-paid order safely (does not overwrite payment_id)
        dup_payload = json.dumps({
            "event": "order.paid",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_WH_OTHER",
                        "order_id": "order_WH_001",
                    }
                }
            },
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_ok):
            res_dup = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=dup_payload,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
            )
        self.assertEqual(res_dup.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.razorpay_payment_id, "pay_WH_001")

    @override_settings(RAZORPAY_WEBHOOK_SECRET="")
    def test_webhook_missing_secret_returns_clean_503(self):
        res = self.client.post(
            "/api/payments/razorpay/webhook/",
            data=json.dumps({"event": "order.paid"}),
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE="any_sig",
        )
        self.assertEqual(res.status_code, 503)
        self.assertIn("error", res.json())

    @override_settings(RAZORPAY_KEY_ID="", RAZORPAY_KEY_SECRET="")
    def test_create_order_missing_keys_returns_clean_503(self):
        res = self.client.post(
            "/api/payments/razorpay/create-order/",
            {"order_id": self.order.id},
            format="json",
        )
        self.assertEqual(res.status_code, 503)

    def test_admin_refund_rejects_non_admin_user(self):
        res = self.client.post(
            "/api/admin-portal/payments/refund/",
            {"order_id": self.order.id},
            format="json",
        )
        self.assertIn(res.status_code, (401, 403))

    def test_admin_refund_success_unpaid_and_already_refunded(self):
        def fake_admin_perm(self_perm, request, view):
            request.admin_user = {"_id": "adm-1", "username": "testadmin", "admin_role": "super_admin", "permissions": ["accounting"]}
            return True

        with patch("apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission", fake_admin_perm):
            # Unpaid order rejected
            res_unpaid = self.client.post(
                "/api/admin-portal/payments/refund/",
                {"order_id": self.order.id},
                format="json",
            )
            self.assertEqual(res_unpaid.status_code, 400)

            # Mark paid with trusted DB razorpay_payment_id
            self.order.payment_status = "PAID"
            self.order.razorpay_order_id = "order_REF_001"
            self.order.razorpay_payment_id = "pay_DB_REF_001"
            self.order.save(update_fields=["payment_status", "razorpay_order_id", "razorpay_payment_id"])

            mock_rzp = MagicMock()
            mock_rzp.payment.refund.return_value = {"id": "rfnd_TEST_999", "amount": 49950, "status": "processed"}
            with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
                res_ok = self.client.post(
                    "/api/admin-portal/payments/refund/",
                    {"order_id": self.order.id, "payment_id": "pay_SPOOFED_999"},
                    format="json",
                )
            self.assertEqual(res_ok.status_code, 200)
            self.assertTrue(res_ok.data["success"])
            self.assertEqual(res_ok.data["refund_id"], "rfnd_TEST_999")
            self.assertEqual(res_ok.data["amount_paise"], 49950)
            self.assertEqual(res_ok.data["payment_status"], "REFUNDED")

            # Must use DB payment_id, never spoofed payment_id
            mock_rzp.payment.refund.assert_called_once_with("pay_DB_REF_001", {"amount": 49950})
            self.order.refresh_from_db()
            self.assertEqual(self.order.payment_status, "REFUNDED")

            # Already-refunded rejected cleanly
            res_again = self.client.post(
                "/api/admin-portal/payments/refund/",
                {"order_id": self.order.id},
                format="json",
            )
            self.assertEqual(res_again.status_code, 400)

    def test_webhook_rejects_amount_and_currency_mismatch(self):
        self.order.razorpay_order_id = "order_WH_CHECK_001"
        self.order.save(update_fields=["razorpay_order_id"])

        mock_rzp = MagicMock()
        mock_rzp.utility.verify_webhook_signature.return_value = True

        # Wrong amount (100 paise instead of 49950)
        bad_amount_body = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_BAD_AMT",
                        "order_id": "order_WH_CHECK_001",
                        "amount": 100,
                        "currency": "INR",
                    }
                }
            },
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            res_amt = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=bad_amount_body,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_bad_amt_001",
            )
        self.assertEqual(res_amt.status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PENDING")

        # Wrong currency (USD instead of INR)
        bad_curr_body = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_BAD_CURR",
                        "order_id": "order_WH_CHECK_001",
                        "amount": 49950,
                        "currency": "USD",
                    }
                }
            },
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            res_curr = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=bad_curr_body,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_bad_curr_001",
            )
        self.assertEqual(res_curr.status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PENDING")

    def test_webhook_duplicate_ignored_and_late_failure_cannot_downgrade_paid_order(self):
        self.order.razorpay_order_id = "order_WH_DUP_001"
        self.order.save(update_fields=["razorpay_order_id"])

        mock_rzp = MagicMock()
        mock_rzp.utility.verify_webhook_signature.return_value = True

        paid_body = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_WH_OK_001",
                        "order_id": "order_WH_DUP_001",
                        "amount": 49950,
                        "currency": "INR",
                    }
                }
            },
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            first = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=paid_body,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_paid_001",
            )
            dup = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=paid_body,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_paid_001",
            )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(dup.status_code, 200)
        self.assertEqual(dup.json().get("status"), "duplicate_ignored")
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PAID")

        # Late payment.failed event must NOT downgrade already-PAID order
        fail_body = json.dumps({
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_WH_LATE_FAIL",
                        "order_id": "order_WH_DUP_001",
                        "error_description": "Delayed failure event",
                    }
                }
            },
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            late_fail = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=fail_body,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_late_fail_001",
            )
        self.assertEqual(late_fail.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "PAID")

    def test_webhook_before_verify_returns_already_paid_idempotently(self):
        self.order.razorpay_order_id = "order_WH_EARLY_001"
        self.order.save(update_fields=["razorpay_order_id"])

        mock_rzp = MagicMock()
        mock_rzp.utility.verify_webhook_signature.return_value = True
        mock_rzp.utility.verify_payment_signature.return_value = True

        paid_body = json.dumps({
            "event": "order.paid",
            "payload": {
                "order": {
                    "entity": {
                        "id": "order_WH_EARLY_001",
                        "amount": 49950,
                        "amount_paid": 49950,
                        "currency": "INR",
                    }
                },
                "payment": {
                    "entity": {
                        "id": "pay_WH_EARLY_001",
                        "order_id": "order_WH_EARLY_001",
                        "amount": 49950,
                        "currency": "INR",
                    }
                },
            },
        })
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            wh_res = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=paid_body,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_early_001",
            )
            verify_res = self.client.post(
                "/api/payments/razorpay/verify/",
                {
                    "order_id": self.order.id,
                    "razorpay_payment_id": "pay_WH_EARLY_001",
                    "razorpay_signature": "valid_sig",
                },
                format="json",
            )
        self.assertEqual(wh_res.status_code, 200)
        self.assertEqual(verify_res.status_code, 200)
        self.assertEqual(verify_res.data["status"], "already_paid")

    def test_captured_payment_partial_and_full_refunds_via_admin_transaction_endpoint(self):
        def fake_admin_perm(self_perm, request, view):
            request.admin_user = {"_id": "adm-1", "username": "testadmin", "admin_role": "super_admin", "permissions": ["accounting"]}
            return True

        self.order.total_amount = Decimal("500.00")
        self.order.payment_status = "PAID"
        self.order.razorpay_order_id = "order_CAP_500"
        self.order.razorpay_payment_id = "pay_CAP_500"
        self.order.save(update_fields=["total_amount", "payment_status", "razorpay_order_id", "razorpay_payment_id"])

        txn = PaymentTransaction.objects.create(
            order=self.order,
            transaction_id="pay_CAP_500",
            payment_method="RAZORPAY",
            payment_gateway="RAZORPAY",
            razorpay_order_id="order_CAP_500",
            razorpay_payment_id="pay_CAP_500",
            amount=Decimal("500.00"),
            currency="INR",
            status="CAPTURED",
            verification_status="VERIFIED",
        )

        mock_rzp = MagicMock()
        with patch("apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission", fake_admin_perm), \
             patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):

            # 1. Partial refund ₹100 (processed immediately)
            mock_rzp.payment.refund.return_value = {"id": "rfnd_P1", "amount": 10000, "status": "processed"}
            r1 = self.client.post(
                f"/api/admin-portal/payments/{txn.id}/refund/",
                {"amount": "100.00", "reason": "Partial adjustment"},
                format="json",
            )
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.data["payment_status"], "PARTIALLY_REFUNDED")
            self.assertEqual(r1.data["remaining_refundable"], 400.0)
            txn.refresh_from_db()
            self.assertEqual(txn.refunded_amount, Decimal("100.00"))
            self.assertEqual(txn.amount, Decimal("500.00"))  # Original captured amount preserved

            # 2. Refund exceeding remaining balance (₹450 > ₹400) rejected cleanly
            r_over = self.client.post(
                f"/api/admin-portal/payments/{txn.id}/refund/",
                {"amount": "450.00", "reason": "Too much"},
                format="json",
            )
            self.assertEqual(r_over.status_code, 400)

            # 3. Second partial refund ₹400 returns pending -> stays PROCESSING until webhook
            mock_rzp.payment.refund.return_value = {"id": "rfnd_P2", "amount": 40000, "status": "pending"}
            r2 = self.client.post(
                f"/api/admin-portal/payments/{txn.id}/refund/",
                {"amount": "400.00", "reason": "Remaining balance"},
                format="json",
            )
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.data["refund_status"], "PROCESSING")
            txn.refresh_from_db()
            self.assertEqual(txn.refunded_amount, Decimal("100.00"))
            self.assertEqual(txn.status, "PARTIALLY_REFUNDED")

            # Duplicate over-refund blocked while ₹400 is in-flight
            r_dup = self.client.post(
                f"/api/admin-portal/payments/{txn.id}/refund/",
                {"amount": "50.00", "reason": "Duplicate while pending"},
                format="json",
            )
            self.assertEqual(r_dup.status_code, 400)

            # 4. refund.processed webhook completes rfnd_P2 -> adds ₹400 (NOT overwrite!) -> REFUNDED
            mock_rzp.utility.verify_webhook_signature.return_value = True
            wh_processed = json.dumps({
                "event": "refund.processed",
                "payload": {
                    "refund": {"entity": {"id": "rfnd_P2", "payment_id": "pay_CAP_500", "amount": 40000}},
                },
            })
            wh_res = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=wh_processed,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_rfnd_p2_done",
            )
            self.assertEqual(wh_res.status_code, 200)
            txn.refresh_from_db()
            self.order.refresh_from_db()
            self.assertEqual(txn.refunded_amount, Decimal("500.00"))
            self.assertEqual(txn.status, "REFUNDED")
            self.assertEqual(self.order.payment_status, "REFUNDED")

            # Duplicate refund.processed webhook must not double-count or fail
            wh_dup = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=wh_processed,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_rfnd_p2_done_dup",
            )
            self.assertEqual(wh_dup.status_code, 200)
            txn.refresh_from_db()
            self.assertEqual(txn.refunded_amount, Decimal("500.00"))

            # Already fully refunded rejects further refunds
            r_extra = self.client.post(
                f"/api/admin-portal/payments/{txn.id}/refund/",
                {"amount": "1.00", "reason": "After full refund"},
                format="json",
            )
            self.assertEqual(r_extra.status_code, 400)

    def test_refund_rejects_failed_and_authorized_transactions(self):
        def fake_admin_perm(self_perm, request, view):
            request.admin_user = {"_id": "adm-1", "username": "testadmin", "admin_role": "super_admin", "permissions": ["accounting"]}
            return True

        with patch("apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission", fake_admin_perm):
            for bad_status in ("FAILED", "AUTHORIZED", "CREATED"):
                txn = PaymentTransaction.objects.create(
                    order=self.order,
                    transaction_id=f"pay_{bad_status}_1",
                    payment_method="RAZORPAY",
                    payment_gateway="RAZORPAY",
                    amount=Decimal("499.50"),
                    currency="INR",
                    status=bad_status,
                )
                res = self.client.post(
                    f"/api/admin-portal/payments/{txn.id}/refund/",
                    {"amount": "100.00", "reason": "Should fail"},
                    format="json",
                )
                self.assertEqual(res.status_code, 400)
                self.assertEqual(RefundRequest.objects.filter(payment=txn).count(), 0)

    def test_out_of_order_refund_webhooks_and_unknown_order_id(self):
        self.order.total_amount = Decimal("300.00")
        self.order.razorpay_order_id = "order_OOO_300"
        self.order.razorpay_payment_id = "pay_OOO_300"
        self.order.payment_status = "PAID"
        self.order.save(update_fields=["total_amount", "razorpay_order_id", "razorpay_payment_id", "payment_status"])
        txn = PaymentTransaction.objects.create(
            order=self.order,
            transaction_id="pay_OOO_300",
            payment_method="RAZORPAY",
            payment_gateway="RAZORPAY",
            razorpay_order_id="order_OOO_300",
            razorpay_payment_id="pay_OOO_300",
            amount=Decimal("300.00"),
            currency="INR",
            status="CAPTURED",
        )

        mock_rzp = MagicMock()
        mock_rzp.utility.verify_webhook_signature.return_value = True
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            # Out-of-order: refund.processed arrives BEFORE refund.created
            r_proc = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=json.dumps({
                    "event": "refund.processed",
                    "payload": {"refund": {"entity": {"id": "rfnd_OOO_1", "payment_id": "pay_OOO_300", "amount": 10000}}},
                }),
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_ooo_proc",
            )
            r_created = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=json.dumps({
                    "event": "refund.created",
                    "payload": {"refund": {"entity": {"id": "rfnd_OOO_1", "payment_id": "pay_OOO_300", "amount": 10000}}},
                }),
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_ooo_created",
            )
            # refund.failed creates failed record without reducing balance
            r_fail = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=json.dumps({
                    "event": "refund.failed",
                    "payload": {"refund": {"entity": {"id": "rfnd_OOO_FAIL", "payment_id": "pay_OOO_300", "amount": 5000}}},
                }),
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_ooo_fail",
            )
            # Unknown Razorpay order ID returns 200 safely without crashing
            r_unknown = self.client.post(
                "/api/payments/razorpay/webhook/",
                data=json.dumps({
                    "event": "payment.captured",
                    "payload": {"payment": {"entity": {"id": "pay_UNK", "order_id": "order_DOES_NOT_EXIST", "amount": 10000, "currency": "INR"}}},
                }),
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="valid_sig",
                HTTP_X_RAZORPAY_EVENT_ID="evt_unknown_order",
            )
        self.assertEqual(r_proc.status_code, 200)
        self.assertEqual(r_created.status_code, 200)
        self.assertEqual(r_fail.status_code, 200)
        self.assertEqual(r_unknown.status_code, 200)
        txn.refresh_from_db()
        self.assertEqual(txn.refunded_amount, Decimal("100.00"))
        self.assertEqual(txn.status, "PARTIALLY_REFUNDED")
        self.assertEqual(RefundRequest.objects.get(refund_transaction_id="rfnd_OOO_1").status, "COMPLETED")
        self.assertEqual(RefundRequest.objects.get(refund_transaction_id="rfnd_OOO_FAIL").status, "FAILED")

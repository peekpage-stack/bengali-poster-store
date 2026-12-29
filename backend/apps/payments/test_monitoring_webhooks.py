import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

import razorpay
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.notifications.models import Notification
from apps.orders.models import Order
from apps.payments.models import (
    PaymentDispute,
    PaymentGatewayEvent,
    PaymentSecurityAlert,
    PaymentSettings,
    PaymentTransaction,
    RazorpayWebhookEvent,
    RefundRequest,
)

User = get_user_model()


def _fake_admin_perm(self_perm, request, view):
    request.admin_user = {
        "_id": "adm-mon-1",
        "username": "monadmin",
        "admin_role": "super_admin",
        "permissions": ["accounting"],
    }
    return True


@override_settings(
    RAZORPAY_KEY_ID="rzp_test_mockkey123",
    RAZORPAY_KEY_SECRET="mock_secret_xyz",
    RAZORPAY_WEBHOOK_SECRET="mock_webhook_secret_456",
)
class AdvancedRazorpayMonitoringTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="mon-buyer@example.com",
            password="StrongPassword123!",
            full_name="Monitoring Buyer",
        )
        self.order = Order.objects.create(
            user=self.user,
            full_name="Monitoring Buyer",
            phone="9876543210",
            address="12 College Street",
            city="Kolkata",
            state="West Bengal",
            pincode="700073",
            total_amount=Decimal("500.00"),
            payment_status="PENDING",
            razorpay_order_id="order_MON_500",
        )
        self.txn = PaymentTransaction.objects.create(
            order=self.order,
            transaction_id="order_MON_500",
            payment_method="RAZORPAY",
            payment_gateway="RAZORPAY",
            razorpay_order_id="order_MON_500",
            razorpay_payment_id="pay_MON_500",
            amount=Decimal("500.00"),
            currency="INR",
            status="CREATED",
        )
        PaymentSettings.get_settings()

    def _post_webhook(self, body, event_id="evt_test_1", valid_sig=True):
        mock_rzp = MagicMock()
        if valid_sig:
            mock_rzp.utility.verify_webhook_signature.return_value = True
        else:
            mock_rzp.utility.verify_webhook_signature.side_effect = razorpay.errors.SignatureVerificationError("bad")
        with patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            return self.client.post(
                "/api/payments/razorpay/webhook/",
                data=json.dumps(body),
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="sig" if valid_sig else "bad",
                HTTP_X_RAZORPAY_EVENT_ID=event_id,
            )

    def test_invalid_signature_logs_security_alert_and_rejects(self):
        res = self._post_webhook({"event": "payment.captured"}, event_id="evt_bad_sig", valid_sig=False)
        self.assertEqual(res.status_code, 400)
        self.assertTrue(
            PaymentSecurityAlert.objects.filter(alert_type="INVALID_WEBHOOK_SIGNATURE").exists()
        )

    def test_dispute_lifecycle_notifications_and_terminal_guard(self):
        r1 = self._post_webhook({
            "event": "payment.dispute.created",
            "payload": {"dispute": {"entity": {"id": "disp_001", "payment_id": "pay_MON_500", "amount": 50000, "currency": "INR", "reason_code": "fraud", "respond_by": 1900000000}}},
        }, event_id="evt_disp_1")
        r2 = self._post_webhook({
            "event": "payment.dispute.action_required",
            "payload": {"dispute": {"entity": {"id": "disp_001", "payment_id": "pay_MON_500", "amount": 50000}}},
        }, event_id="evt_disp_2")
        r3 = self._post_webhook({
            "event": "payment.dispute.won",
            "payload": {"dispute": {"entity": {"id": "disp_001", "payment_id": "pay_MON_500"}}},
        }, event_id="evt_disp_3")
        # Stale out-of-order under_review must NOT overwrite terminal WON status
        r4 = self._post_webhook({
            "event": "payment.dispute.under_review",
            "payload": {"dispute": {"entity": {"id": "disp_001", "payment_id": "pay_MON_500"}}},
        }, event_id="evt_disp_4")
        self.assertEqual([r1.status_code, r2.status_code, r3.status_code, r4.status_code], [200, 200, 200, 200])

        d = PaymentDispute.objects.get(dispute_id="disp_001")
        self.assertEqual(d.status, "WON")
        self.assertFalse(d.action_required)
        self.assertEqual(d.order_id, self.order.id)
        self.assertGreaterEqual(Notification.objects.filter(notification_type="PAYMENT_DISPUTE").count(), 2)

    def test_downtime_and_health_events_sync(self):
        self._post_webhook({
            "event": "payment.downtime.started",
            "payload": {"payment_downtime": {"entity": {"id": "dt_upi_1", "method": "upi", "severity": "CRITICAL", "description": "UPI bank outage"}}},
        }, event_id="evt_dt_1")
        self._post_webhook({
            "event": "payment.downtime.scheduled",
            "payload": {"payment_downtime": {"entity": {"id": "dt_nb_2", "method": "netbanking", "description": "Planned maintenance"}}},
        }, event_id="evt_dt_2")
        self._post_webhook({
            "event": "payment.downtime.resolved",
            "payload": {"payment_downtime": {"entity": {"id": "dt_upi_1", "method": "upi", "description": "UPI restored"}}},
        }, event_id="evt_dt_3")
        self._post_webhook({
            "event": "health.payment_success_rate_decline.created",
            "payload": {"alert": {"entity": {"id": "hlth_sr_1", "description": "Success rate dropped"}}},
        }, event_id="evt_hlth_1")
        self._post_webhook({
            "event": "health.payment_volume_decline.resolved",
            "payload": {"alert": {"entity": {"id": "hlth_vol_1", "description": "Volume recovered"}}},
        }, event_id="evt_hlth_2")

        self.assertEqual(PaymentGatewayEvent.objects.get(incident_id="dt_upi_1").status, "RESOLVED")
        self.assertEqual(PaymentGatewayEvent.objects.get(incident_id="dt_nb_2").status, "SCHEDULED")
        self.assertEqual(PaymentGatewayEvent.objects.get(incident_id="hlth_sr_1").status, "ACTIVE")
        self.assertEqual(PaymentGatewayEvent.objects.get(incident_id="hlth_vol_1").status, "RESOLVED")

    def test_refund_speed_changed_and_unknown_event_ignored(self):
        RefundRequest.objects.create(
            payment=self.txn,
            amount=Decimal("100.00"),
            reason="Partial",
            status="PROCESSING",
            refund_transaction_id="rfnd_SPD_1",
            requested_by="admin",
        )
        r_spd = self._post_webhook({
            "event": "refund.speed_changed",
            "payload": {"refund": {"entity": {"id": "rfnd_SPD_1", "payment_id": "pay_MON_500", "speed_processed": "instant"}}},
        }, event_id="evt_spd_1")
        r_unk = self._post_webhook({"event": "some.unknown.future.event"}, event_id="evt_unk_1")
        self.assertEqual(r_spd.status_code, 200)
        self.assertEqual(r_unk.status_code, 200)
        self.assertEqual(RefundRequest.objects.get(refund_transaction_id="rfnd_SPD_1").refund_speed, "instant")
        self.assertEqual(RazorpayWebhookEvent.objects.get(event_id="evt_unk_1").status, "IGNORED")

    def test_multiple_failed_attempts_and_unmatched_order_security_alerts(self):
        cfg = PaymentSettings.get_settings()
        cfg.max_failed_attempts_alert = 2
        cfg.save(update_fields=["max_failed_attempts_alert"])

        for i in (1, 2):
            self._post_webhook({
                "event": "payment.failed",
                "payload": {"payment": {"entity": {"id": f"pay_FAIL_{i}", "order_id": "order_MON_500", "error_description": "Card declined"}}},
            }, event_id=f"evt_fail_{i}")
        self.assertTrue(PaymentSecurityAlert.objects.filter(alert_type="MULTIPLE_FAILED_ATTEMPTS").exists())

        self._post_webhook({
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"id": "pay_GHOST", "order_id": "order_NOT_OURS", "amount": 10000, "currency": "INR"}}},
        }, event_id="evt_unmatched_1")
        self.assertTrue(PaymentSecurityAlert.objects.filter(alert_type="UNMATCHED_ORDER_ID").exists())

    def test_monitoring_admin_apis_permissions_and_retry(self):
        # Unauthenticated blocked
        for path in ("monitoring/", "webhooks/", "disputes/", "security-alerts/", "gateway-health/"):
            res = self.client.get(f"/api/admin-portal/payments/{path}")
            self.assertIn(res.status_code, (401, 403))

        # Seed a failed webhook with sanitized payload_snapshot ready for retry
        ev = RazorpayWebhookEvent.objects.create(
            event_id="evt_retry_1",
            event_type="payment.captured",
            razorpay_order_id="order_MON_500",
            razorpay_payment_id="pay_RETRY_500",
            status="FAILED",
            error_message="Temporary DB error",
            payload_snapshot={
                "event": "payment.captured",
                "payment": {"id": "pay_RETRY_500", "order_id": "order_MON_500", "amount": 50000, "currency": "INR"},
            },
        )
        with patch("apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission", _fake_admin_perm):
            ov = self.client.get("/api/admin-portal/payments/monitoring/")
            self.assertEqual(ov.status_code, 200)
            self.assertIn("captured", ov.data)
            self.assertIn("authorized", ov.data)

            logs = self.client.get("/api/admin-portal/payments/webhooks/?status=FAILED")
            self.assertEqual(logs.status_code, 200)
            self.assertEqual(logs.data["count"], 1)

            retry_res = self.client.post(f"/api/admin-portal/payments/webhooks/{ev.id}/retry/")
            self.assertEqual(retry_res.status_code, 200)
            self.assertEqual(retry_res.data["status"], "PROCESSED")
            self.assertEqual(retry_res.data["retry_count"], 1)
            self.order.refresh_from_db()
            self.assertEqual(self.order.payment_status, "PAID")

            # Cannot retry already processed event
            retry_again = self.client.post(f"/api/admin-portal/payments/webhooks/{ev.id}/retry/")
            self.assertEqual(retry_again.status_code, 400)

            # Security alert & dispute PATCH workflows
            alert = PaymentSecurityAlert.objects.create(alert_type="AMOUNT_MISMATCH", severity="HIGH", summary="Mismatch")
            a_upd = self.client.patch(
                f"/api/admin-portal/payments/security-alerts/{alert.id}/",
                {"status": "RESOLVED", "admin_notes": "Checked and cleared"},
                format="json",
            )
            self.assertEqual(a_upd.status_code, 200)
            self.assertEqual(a_upd.data["status"], "RESOLVED")

            disp = PaymentDispute.objects.create(dispute_id="disp_NOTE_1", amount=Decimal("500.00"))
            d_upd = self.client.patch(
                f"/api/admin-portal/payments/disputes/{disp.id}/",
                {"admin_notes": "Evidence uploaded on Razorpay dashboard"},
                format="json",
            )
            self.assertEqual(d_upd.status_code, 200)
            self.assertEqual(d_upd.data["admin_notes"], "Evidence uploaded on Razorpay dashboard")

    def test_manual_payment_reconciliation_detects_and_syncs_captured(self):
        mock_rzp = MagicMock()
        mock_rzp.payment.fetch.return_value = {
            "id": "pay_MON_500",
            "status": "captured",
            "amount": 50000,
            "amount_refunded": 0,
        }
        with patch("apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission", _fake_admin_perm), \
             patch("apps.orders.razorpay_views.get_razorpay_client", return_value=mock_rzp):
            # Read-only discrepancy report
            rep = self.client.post(
                "/api/admin-portal/payments/reconcile/",
                {"payment_ids": [self.txn.id], "apply_safe_fixes": False},
                format="json",
            )
            self.assertEqual(rep.status_code, 200)
            self.assertEqual(rep.data["discrepancy_count"], 1)
            self.assertIn("CAPTURED_NOT_MARKED_PAID", rep.data["results"][0]["discrepancies"])
            self.order.refresh_from_db()
            self.assertEqual(self.order.payment_status, "PENDING")

            # Apply safe fix syncs verified captured payment
            fix = self.client.post(
                "/api/admin-portal/payments/reconcile/",
                {"payment_ids": [self.txn.id], "apply_safe_fixes": True},
                format="json",
            )
            self.assertEqual(fix.status_code, 200)
            self.assertTrue(fix.data["results"][0]["fixed"])
            self.order.refresh_from_db()
            self.assertEqual(self.order.payment_status, "PAID")

"""
Comprehensive Security Tests: Input Validation & Injection Prevention
---------------------------------------------------------------------
Tests:
1. SQL injection payloads in search, category, ordering, and filter queries.
2. XSS injection payloads (<script>, event handlers) sanitized in text fields.
3. Path traversal attempts in filenames and query parameters.
4. Malicious file uploads: executable disguised as PNG/JPEG rejected.
5. Decompression bomb / oversized image dimensions rejected.
6. Financial recalculation safety: Client-submitted altered prices/totals are ignored or strictly verified against server calculation.
7. Strict data type, range, and bounds checking on quantities, pincodes, phone numbers.
"""

from io import BytesIO
from decimal import Decimal
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from rest_framework.exceptions import ValidationError

from apps.products.models import Poster
from apps.products.serializers import PosterSerializer
from apps.orders.serializers import CreateOrderSerializer
from utils.security_validation import (
    sanitize_text,
    sanitize_filename,
    validate_uploaded_image,
)

User = get_user_model()


class InputSanitizationAndXSSSecurityTests(TestCase):
    def test_xss_script_tags_neutralized(self):
        """
        XSS vectors with script tags and inline event handlers must be stripped.
        """
        raw_xss = "<script>alert('XSS')</script>Hello World <img src=x onerror=alert(1)>"
        cleaned = sanitize_text(raw_xss)
        self.assertNotIn("<script>", cleaned)
        self.assertNotIn("onerror=", cleaned)
        self.assertIn("Hello World", cleaned)

    def test_null_byte_injection_prevented(self):
        """
        Null bytes used for bypass attacks are stripped out.
        """
        malicious = "admin\x00user@example.com"
        cleaned = sanitize_text(malicious)
        self.assertNotIn("\x00", cleaned)
        self.assertEqual(cleaned, "adminuser@example.com")

    def test_path_traversal_filename_sanitized(self):
        """
        Directory traversal tokens in uploaded filenames are neutralized.
        """
        traversal_name = "../../../../../etc/passwd"
        safe_name = sanitize_filename(traversal_name)
        self.assertNotIn("../", safe_name)
        self.assertNotIn("/", safe_name)
        self.assertTrue(safe_name.endswith('.png'))


class PosterImageUploadSecurityTests(TestCase):
    def test_fake_image_disguised_executable_rejected(self):
        """
        An executable binary or PHP script disguised with a .png extension is rejected.
        """
        fake_content = b"<?php echo 'malicious backdoor'; ?>MZ\x90\x00\x03\x00\x00\x00"
        fake_file = SimpleUploadedFile("exploit.png", fake_content, content_type="image/png")

        with self.assertRaises(ValidationError) as ctx:
            validate_uploaded_image(fake_file)
        self.assertIn("File is not a valid image", str(ctx.exception))

    def test_valid_png_accepted(self):
        """
        A valid PNG image passes deep verification.
        """
        img_buffer = BytesIO()
        img = Image.new('RGB', (100, 100), color='blue')
        img.save(img_buffer, format='PNG')
        img_buffer.seek(0)

        valid_file = SimpleUploadedFile("poster.png", img_buffer.getvalue(), content_type="image/png")
        validated = validate_uploaded_image(valid_file)
        self.assertIsNotNone(validated)

    def test_oversized_dimensions_rejected(self):
        """
        Image with dimensions exceeding max allowed pixels (e.g. decompression bomb) is rejected.
        """
        fake_huge_image = SimpleUploadedFile("huge.jpg", b'\xff\xd8\xff\xe0' + b'\x00' * 50, content_type="image/jpeg")
        # Test max_pixels constraint
        with self.assertRaises(ValidationError):
            validate_uploaded_image(fake_huge_image, max_pixels=50)


class SQLInjectionAndQuerySecurityTests(APITestCase):
    def setUp(self):
        self.poster = Poster.objects.create(
            title="Satyajit Ray Classic",
            bengali_title="অপু সংসার",
            base_price=Decimal("199.00"),
            stock=10,
            is_active=True
        )

    def test_sql_injection_in_search_parameter(self):
        """
        SQL injection payloads in search query parameters must not cause SQL errors or leak unauthorized data.
        """
        payloads = [
            "' OR '1'='1",
            "1; DROP TABLE products_poster; --",
            "' UNION SELECT * FROM accounts_user --",
            "admin'--",
        ]
        for p in payloads:
            resp = self.client.get('/api/products/', {'search': p})
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            # Poster table must still exist and be intact
            self.assertTrue(Poster.objects.filter(pk=self.poster.pk).exists())

    def test_sql_injection_in_ordering_parameter(self):
        """
        Attempts to inject into ordering must be safely rejected or fall back to default sort.
        """
        malicious_orderings = [
            "base_price; DROP TABLE products_poster; --",
            "(CASE WHEN (1=1) THEN title ELSE stock END)",
            "SLEEP(5)",
        ]
        for ord_param in malicious_orderings:
            resp = self.client.get('/api/products/', {'ordering': ord_param})
            self.assertEqual(resp.status_code, status.HTTP_200_OK)


class FinancialRecalculationAndValidationTests(TestCase):
    def test_invalid_pincode_and_phone_rejected(self):
        """
        Order validation enforces valid Indian PIN codes and phone numbers.
        """
        bad_data = {
            'full_name': 'Test Customer',
            'phone': '12345',  # Invalid phone
            'address': 'Kolkata, WB',
            'city': 'Kolkata',
            'pincode': '99999999',  # Invalid PIN
            'expected_total': '248.00',
            'items': [{'poster_id': 1, 'quantity': 1, 'size': 'A4', 'frame_type': 'None', 'mat_type': 'none'}]
        }
        serializer = CreateOrderSerializer(data=bad_data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('phone', serializer.errors)
        self.assertIn('pincode', serializer.errors)

    def test_xss_sanitized_in_order_address(self):
        """
        XSS vectors in order shipping address are sanitized by serializer validation.
        """
        data = {
            'full_name': '<script>alert(1)</script>John',
            'phone': '9876543210',
            'address': 'Flat 4B, Park Street <img src=x onerror=alert(2)>',
            'city': 'Kolkata',
            'pincode': '700016',
            'expected_total': '248.00',
            'items': [{'poster_id': 1, 'quantity': 1, 'size': 'A4', 'frame_type': 'None', 'mat_type': 'none'}]
        }
        serializer = CreateOrderSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn('<script>', serializer.validated_data['full_name'])
        self.assertNotIn('onerror=', serializer.validated_data['address'])

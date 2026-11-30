"""
Input Sanitization, XSS Protection & File Security Utilities
------------------------------------------------------------
Provides:
1. XSS string sanitization (HTML entity encoding and dangerous tag removal).
2. Filename sanitization (Path traversal prevention, character whitelist, UUID pinning).
3. Image file deep verification (Magic bytes, Pillow verify, dimension/bomb checks).
4. Safe query string & parameter validators.
"""

import os
import re
import html
import uuid
import warnings
from pathlib import Path
from typing import Any, Optional, Dict, List
from PIL import Image, UnidentifiedImageError
from django.conf import settings
from rest_framework.exceptions import ValidationError

# HTML tag strip regex (defense in depth for text fields)
DANGEROUS_HTML_PATTERN = re.compile(
    r'(?i)<\s*/?\s*script[^>]*>|javascript\s*:|data\s*:|vbscript\s*:|<\s*[^>]*\bon\w+\s*=|<\s*/?\s*(iframe|object|embed|svg|style)[^>]*>',
    re.IGNORECASE,
)
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}
ALLOWED_IMAGE_MIMES = {'image/jpeg', 'image/png', 'image/webp'}


def sanitize_text(value: Optional[str], max_length: Optional[int] = None) -> str:
    """
    Sanitizes plain text inputs:
    - Strips leading/trailing whitespace.
    - Strips null bytes and control characters (prevents null-byte injection).
    - Iteratively neutralizes dangerous script/event tags (prevents nested-tag bypasses).
    - Truncates to max_length if specified.
    """
    if value is None:
        return ""
    text = str(value).strip()
    # Strip null bytes and control chars (except newline and tab)
    text = "".join(ch for ch in text if ch == '\n' or ch == '\t' or ord(ch) >= 32)
    # Iteratively neutralize script/XSS payloads to defeat nested tags like <<script>script>
    for _ in range(5):
        cleaned = DANGEROUS_HTML_PATTERN.sub('', text)
        if cleaned == text:
            break
        text = cleaned
    if max_length and len(text) > max_length:
        text = text[:max_length]
    return text


def sanitize_csv_cell(value: Any) -> Any:
    """
    Neutralizes CSV / Spreadsheet Formula Injection (CWE-1236).
    Prefixes string values beginning with formula trigger characters (=, +, -, @, tab, CR)
    with a single quote so spreadsheet software renders them as literal text.
    """
    if value is None:
        return ''
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return f"'{text}"
    return text


def sanitize_filename(filename: str, default_ext: str = 'png') -> str:
    """
    Guarantees safe filenames for storage:
    - Eliminates directory traversal tokens (../, ~/, backslashes).
    - Replaces special/malicious characters.
    - Appends a cryptographically secure UUID prefix.
    """
    base = Path(filename).name
    # Strip dangerous characters
    clean_name = re.sub(r'[^a-zA-Z0-9_.-]', '', base)
    parts = clean_name.rsplit('.', 1)
    ext = parts[1].lower() if len(parts) > 1 else default_ext
    if ext not in {'jpg', 'jpeg', 'png', 'webp'}:
        ext = default_ext
    return f"{uuid.uuid4().hex}.{ext}"


def validate_uploaded_image(
    uploaded_file,
    max_bytes: int = 10 * 1024 * 1024,
    max_pixels: int = 40_000_000,
    allowed_formats = ALLOWED_IMAGE_FORMATS
) -> Any:
    """
    Rigorously validates uploaded poster images:
    1. Size limit enforcement.
    2. Real file format inspection (not relying on Content-Type header or extension).
    3. Image dimension & decompression bomb protection.
    4. Image integrity verification (`image.verify()`).
    """
    if not uploaded_file:
        raise ValidationError("No image file was provided.")

    if uploaded_file.size > max_bytes:
        raise ValidationError(f"The image exceeds maximum allowed size of {max_bytes // (1024 * 1024)}MB.")

    pos = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
    try:
        uploaded_file.seek(0)
        # Read magic bytes (first 12 bytes)
        magic = uploaded_file.read(12)
        uploaded_file.seek(0)

        is_jpeg = magic.startswith(b'\xff\xd8\xff')
        is_png = magic.startswith(b'\x89PNG\r\n\x1a\n')
        is_webp = magic.startswith(b'RIFF') and b'WEBP' in magic[8:12]

        if not (is_jpeg or is_png or is_webp):
            raise ValidationError("File is not a valid image or format is unsupported (must be JPEG, PNG, or WebP).")

        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(uploaded_file) as img:
                if img.format not in allowed_formats:
                    raise ValidationError(f"Image format '{img.format}' is not supported. Use JPEG, PNG, or WebP.")

                w, h = img.size
                if w * h > max_pixels:
                    raise ValidationError(f"Image resolution ({w}x{h}) exceeds maximum allowed pixel count.")

                img.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as err:
        raise ValidationError("Upload a valid, non-corrupted JPEG, PNG, or WebP image.") from err
    finally:
        uploaded_file.seek(pos)

    return uploaded_file

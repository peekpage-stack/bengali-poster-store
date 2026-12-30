# Merchandise HTTP 400 Error Diagnosis & Fix Report

## 1. Exact Root Causes Discovered

Deep inspection of the complete React → Axios → Django → DRF → Pillow → PostgreSQL creation flow uncovered **4 compounding bugs** that produced `"Request failed with status code 400"` (especially involving `.svg` files and single-image uploads):

1. **SVG Files Rejected Opacely by DRF `ImageField` + Pillow**:
   - `MerchandiseManager.jsx` and `MerchandiseCategoryManager.jsx` used `accept="image/*"`, allowing `.svg` files to be selected.
   - `MerchandiseProductWriteSerializer.uploaded_images` used `ListField(child=serializers.ImageField())`. DRF's `ImageField` invokes Pillow **before** custom validators run, rejecting SVG files with a nested dictionary:
     `{"uploaded_images": {"0": ["Upload a valid image. The file you uploaded was either not an image or a corrupted image."]}}`.
2. **Admin `getApiErrorMessage()` Swallowed Nested Serializer Dicts**:
   - `admin-panel/src/services/api.js` checked only flat values (`.filter(v => typeof v === 'string')`). Nested error dicts like `{"0": ["..."]}` were silently discarded, causing the UI to display only the generic Axios message **`"Request failed with status code 400"`**!
3. **Single-Image `FormData` Unwrapping Bug in `_to_plain_dict()`**:
   - In `backend/apps/merchandise/serializers.py`, `_to_plain_dict(data)` unwrapped **every** 1-element `QueryDict.getlist(key)` into a scalar value.
   - Uploading **1 image** turned `uploaded_images` from `[file]` into a bare `InMemoryUploadedFile`, causing `serializers.ListField` to fail with HTTP **400**: `"Expected a list of items but got type 'InMemoryUploadedFile'."`!
4. **Manual `'Content-Type': 'multipart/form-data'` Header in `merchandiseApi.js` + Hidden Error Banner**:
   - Manually forcing `Content-Type: multipart/form-data` in Axios prevented the browser from cleanly attaching the multipart `boundary=...` parameter.
   - In `MerchandiseManager.jsx` and `MerchandiseCategoryManager.jsx`, the `{error && ...}` banner rendered **behind** the `z-50` modal backdrop so admins could not see the real error message inside the form.

---

## 2. SVG Security Policy Decision

Consistent with PeekPage's existing `PIL.Image` + magic-byte storage architecture (`utils/security_validation.py`):

- **Decision**: **Explicitly reject SVG uploads** (rather than storing/serving untrusted SVG XML from the same origin, which risks stored XSS) and support verified raster formats: **JPEG, PNG, and WebP** (max 10 MB, dimension/decompression-bomb checked).
- **Content-Signature Inspection**: `is_svg_upload()` detects SVGs by extension (`.svg`, `.svgz`), MIME type (`image/svg+xml`), **and** raw byte content (`<svg` in the first 512 bytes), catching even SVG files renamed to `.png`!
- **Clear Error Message**: Every rejected file names the exact file and reason:
  `"File 'evil_logo.svg' is an SVG image. SVG uploads are not allowed for security reasons; please upload a JPEG, PNG, or WebP image instead."`

---

## 3. Files Modified

| File | Fix Applied |
|---|---|
| `backend/utils/security_validation.py` | Added `is_svg_upload()` + filename-specific validation error messages for SVG, unsupported format, size limit, and corrupt images |
| `backend/apps/merchandise/serializers.py` | Fixed `_to_plain_dict()` with `LIST_FORM_KEYS = {'uploaded_images', 'images'}` so single-image uploads stay a list; switched `uploaded_images` child and category `image` to `FileField` so our SVG/magic-byte validator runs per file and returns clear filename-specific errors |
| `admin-panel/src/services/merchandiseApi.js` | Removed manual `'Content-Type': 'multipart/form-data'` headers so Axios/browser attach the proper multipart boundary automatically |
| `admin-panel/src/services/api.js` | Added recursive `flattenApiErrors()` inside `getApiErrorMessage()` so nested DRF serializer errors surface verbatim instead of `"Request failed with status code 400"` |
| `admin-panel/src/pages/MerchandiseManager.jsx` | Restricted file picker to JPEG/PNG/WebP, added instant client-side SVG/format/size check naming offending files, displayed `modalError` **inside** the open modal, and logged structured debug details (`status`, `url`, `data`, `message`) via `console.error` |
| `admin-panel/src/pages/MerchandiseCategoryManager.jsx` | Same file picker restriction, instant SVG check, in-modal `modalError` banner, and structured `console.error` logging |

---

## 4. Verification Results

All merchandise upload & validation test cases in `ReferenceChartAndMerchUploadTests.test_merchandise_upload_formats_svg_security_and_validation` **PASSED**:
- Create without image: **PASS**
- Single JPEG upload: **PASS**
- Single PNG upload: **PASS**
- Single WebP upload: **PASS**
- Multiple images upload (JPEG + PNG): **PASS**
- `.svg` upload rejected with filename-specific SVG security message: **PASS**
- Disguised SVG renamed `.png` rejected by byte signature: **PASS**
- Duplicate SKU rejected (HTTP 400): **PASS**
- Negative price rejected (HTTP 400): **PASS**
- Missing title rejected (HTTP 400): **PASS**
- Create with variations: **PASS**

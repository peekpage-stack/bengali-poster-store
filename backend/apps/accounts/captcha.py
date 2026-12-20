import json
import logging
from collections.abc import Mapping
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from django.conf import settings


logger = logging.getLogger(__name__)
RECAPTCHA_VERIFY_URL = 'https://www.google.com/recaptcha/api/siteverify'


class CaptchaVerificationError(Exception):
    def __init__(self, detail, *, code, status_code):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def verify_customer_captcha(request):
    secret = getattr(settings, 'RECAPTCHA_SECRET_KEY', '')
    if settings.APP_ENV == 'development' and not secret:
        return

    data = request.data
    token = data.get('captcha') if isinstance(data, Mapping) else None
    if not isinstance(token, str) or not token.strip():
        raise CaptchaVerificationError(
            'Complete the CAPTCHA before continuing.',
            code='captcha_required',
            status_code=400,
        )
    if not secret:
        raise CaptchaVerificationError(
            'CAPTCHA verification is unavailable.',
            code='captcha_unavailable',
            status_code=503,
        )

    payload = urlencode({'secret': secret, 'response': token.strip()}).encode('ascii')
    provider_request = Request(
        RECAPTCHA_VERIFY_URL,
        data=payload,
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST',
    )
    try:
        with urlopen(provider_request, timeout=5) as response:
            result = json.loads(response.read().decode('utf-8'))
    except (OSError, TimeoutError, ValueError) as error:
        logger.warning(
            'reCAPTCHA provider verification failed.',
            extra={'event': 'captcha_provider_unavailable', 'error_type': type(error).__name__},
        )
        raise CaptchaVerificationError(
            'CAPTCHA verification is temporarily unavailable.',
            code='captcha_unavailable',
            status_code=503,
        ) from error

    expected_hostname = urlsplit(settings.CUSTOMER_FRONTEND_URL).hostname
    if (
        not isinstance(result, dict)
        or result.get('success') is not True
        or result.get('hostname') != expected_hostname
    ):
        raise CaptchaVerificationError(
            'CAPTCHA verification failed. Please try again.',
            code='captcha_invalid',
            status_code=400,
        )

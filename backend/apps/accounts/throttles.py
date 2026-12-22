import hashlib
from collections.abc import Mapping

from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle


class PasswordResetIPThrottle(AnonRateThrottle):
    scope = 'password_reset_ip'


class PasswordResetEmailThrottle(SimpleRateThrottle):
    scope = 'password_reset_email'

    def get_cache_key(self, request, view):
        data = request.data
        if not isinstance(data, Mapping):
            return None
        email = data.get('email', '')
        if not isinstance(email, str) or not email.strip():
            return None

        normalized_email = email.strip().lower()
        identifier = hashlib.sha256(normalized_email.encode('utf-8')).hexdigest()
        return self.cache_format % {
            'scope': self.scope,
            'ident': identifier,
        }


class PasswordResetConfirmThrottle(AnonRateThrottle):
    scope = 'password_reset_confirm'


class IdentifierRateThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        data = request.data
        if not isinstance(data, Mapping):
            return None
        identifier = self.get_identifier(data)
        if not isinstance(identifier, str) or not identifier.strip():
            return None
        digest = hashlib.sha256(
            identifier.strip().casefold().encode('utf-8')
        ).hexdigest()
        return self.cache_format % {
            'scope': self.scope,
            'ident': digest,
        }

    def get_identifier(self, data):
        raise NotImplementedError


class CustomerLoginIdentifierThrottle(IdentifierRateThrottle):
    scope = 'customer_login_identifier'

    def get_identifier(self, data):
        return data.get('identifier', '')


class CustomerLoginIPThrottle(AnonRateThrottle):
    scope = 'customer_login_ip'


class AdminLoginUsernameThrottle(IdentifierRateThrottle):
    scope = 'admin_login_identifier'

    def get_identifier(self, data):
        return data.get('username', '')


class CustomerRegistrationIPThrottle(AnonRateThrottle):
    scope = 'customer_registration'


class AdminLoginIPThrottle(AnonRateThrottle):
    scope = 'admin_login_ip'


class AdminLoginSustainedThrottle(AnonRateThrottle):
    scope = 'admin_login_hour'


class AdminCaptchaIPThrottle(AnonRateThrottle):
    scope = 'admin_captcha_ip'


class CustomerTokenRefreshThrottle(AnonRateThrottle):
    scope = 'customer_token_refresh'


class CustomerLogoutThrottle(AnonRateThrottle):
    scope = 'customer_logout'


class CheckoutUserThrottle(UserRateThrottle):
    scope = 'checkout_user'

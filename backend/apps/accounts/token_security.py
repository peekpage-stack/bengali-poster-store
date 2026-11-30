from django.contrib.auth import get_user_model
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken


PASSWORD_VERSION_CLAIM = 'pwdv'


def password_version(user):
    return salted_hmac(
        'accounts.customer_password_version',
        user.password,
    ).hexdigest()


def password_version_matches(token, user):
    token_version = token.get(PASSWORD_VERSION_CLAIM)
    return bool(token_version and token_version == password_version(user))


class PasswordVersionJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if getattr(user, 'is_deleted', False):
            raise AuthenticationFailed('Customer account is no longer active.')
        if getattr(user, 'is_banned', False):
            raise AuthenticationFailed('Customer account has been suspended.')
        if not password_version_matches(validated_token, user):
            raise AuthenticationFailed('Customer session is no longer valid. Please sign in again.')
        return user


class PasswordVersionTokenRefreshSerializer(TokenRefreshSerializer):
    token_class = RefreshToken

    def validate(self, attrs):
        try:
            refresh = self.token_class(attrs['refresh'])
            user_id = refresh[api_settings.USER_ID_CLAIM]
            user = get_user_model()._default_manager.get(
                **{api_settings.USER_ID_FIELD: user_id}
            )
        except (KeyError, TokenError, get_user_model().DoesNotExist):
            raise InvalidToken('Token is invalid or expired.')

        if (
            not user.is_active
            or getattr(user, 'is_deleted', False)
            or getattr(user, 'is_banned', False)
            or not password_version_matches(refresh, user)
        ):
            raise InvalidToken('Token is invalid or expired.')

        return super().validate(attrs)

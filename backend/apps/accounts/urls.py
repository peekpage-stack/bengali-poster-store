"""
Customer Auth URL Configuration
-------------------------------
Maps customer authentication endpoints under /api/auth/[cite: 1]
"""

from django.urls import path
from .views import (
    MeView,
    LoginView,
    PasswordAwareTokenRefreshView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
    CustomerLogoutView,
)

urlpatterns = [
    # New customer sign-up[cite: 1]
    path('register/', RegisterView.as_view(), name='customer_register'),

    # Existing customer login (Email/Phone + Password + CAPTCHA)[cite: 1]
    path('login/', LoginView.as_view(), name='customer_login'),

    # Fetch logged-in customer's profile details[cite: 1]
    path('me/', MeView.as_view(), name='customer_profile'),

    path(
        'password-reset/',
        PasswordResetRequestView.as_view(),
        name='customer_password_reset',
    ),
    path(
        'password-reset-confirm/',
        PasswordResetConfirmView.as_view(),
        name='customer_password_reset_confirm',
    ),

    # Refresh expired access token using refresh token
    path(
        'token/refresh/',
        PasswordAwareTokenRefreshView.as_view(),
        name='token_refresh',
    ),
    path('logout/', CustomerLogoutView.as_view(), name='customer_logout'),
]
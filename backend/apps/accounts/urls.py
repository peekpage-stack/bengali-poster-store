"""
Customer Auth URL Configuration
-------------------------------
Maps customer authentication endpoints under /api/auth/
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
    GuardianVerificationInfoView,
    GuardianVerificationSubmitView,
    GuardianResendTokenView,
    GuardianWithdrawConsentView,
    GuardianStatusView,
)

urlpatterns = [
    # New customer sign-up[cite: 1]
    path('register/', RegisterView.as_view(), name='customer_register'),

    # Existing customer login (Email/Phone + Password)[cite: 1]
    path('login/', LoginView.as_view(), name='customer_login'),

    # Fetch logged-in customer's profile details[cite: 1]
    path('me/', MeView.as_view(), name='customer_profile'),

    # Phase 6: Parent/Guardian Verification (DPDP Act, 2023)
    path('guardian/status/', GuardianStatusView.as_view(), name='guardian_status'),
    path('guardian/verify-info/', GuardianVerificationInfoView.as_view(), name='guardian_verify_info'),
    path('guardian/verify/', GuardianVerificationSubmitView.as_view(), name='guardian_verify'),
    path('guardian/resend/', GuardianResendTokenView.as_view(), name='guardian_resend'),
    path('guardian/withdraw/', GuardianWithdrawConsentView.as_view(), name='guardian_withdraw'),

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
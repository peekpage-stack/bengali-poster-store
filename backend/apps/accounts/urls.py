"""
Customer Auth URL Configuration
-------------------------------
Maps customer authentication endpoints under /api/auth/[cite: 1]
"""

from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import RegisterView, LoginView, MeView

urlpatterns = [
    # New customer sign-up[cite: 1]
    path('register/', RegisterView.as_view(), name='customer_register'),

    # Existing customer login (Email/Phone + Password + CAPTCHA)[cite: 1]
    path('login/', LoginView.as_view(), name='customer_login'),

    # Fetch logged-in customer's profile details[cite: 1]
    path('me/', MeView.as_view(), name='customer_profile'),

    # Refresh expired access token using refresh token
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]
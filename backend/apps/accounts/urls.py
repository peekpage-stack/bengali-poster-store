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
)
from .address_views import (
    CustomerAddressListCreateView,
    CustomerAddressDetailView,
    CustomerAddressSetDefaultView,
)
from .wishlist_views import (
    WishlistDeleteView,
    WishlistListCreateView,
    WishlistStatusView,
    WishlistSyncView,
)

urlpatterns = [
    # New customer sign-up
    path('register/', RegisterView.as_view(), name='customer_register'),

    # Existing customer login (Email/Phone + Password)
    path('login/', LoginView.as_view(), name='customer_login'),

    # Fetch logged-in customer's profile details
    path('me/', MeView.as_view(), name='customer_profile'),

    # Customer Saved Addresses (max 3 per customer)
    path('addresses/', CustomerAddressListCreateView.as_view(), name='customer_addresses_list_create'),
    path('addresses/<int:pk>/', CustomerAddressDetailView.as_view(), name='customer_address_detail'),
    path('addresses/<int:pk>/set-default/', CustomerAddressSetDefaultView.as_view(), name='customer_address_set_default'),

    # Persistent Customer Wishlist (Posters + Merchandise)
    path('wishlist/', WishlistListCreateView.as_view(), name='customer_wishlist'),
    path('wishlist/sync/', WishlistSyncView.as_view(), name='customer_wishlist_sync'),
    path('wishlist/status/', WishlistStatusView.as_view(), name='customer_wishlist_status'),
    path('wishlist/<str:product_type>/<int:item_id>/', WishlistDeleteView.as_view(), name='customer_wishlist_delete'),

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
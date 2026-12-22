"""
Products App URL Routing
------------------------
Routes requests coming through /api/products/ to either public views or admin views[cite: 1].
"""

from django.urls import path
from .views import (
    PublicPosterListView,
    PublicCategoryListView,
    PublicPosterDetailView,
    PublicGlobalPricingView,
    PublicCalculatePriceView,
    PublicCalculateCartPricingView,
    AdminPosterListCreateView,
    AdminPosterDetailView,
    AdminPosterDuplicateView,
    AdminPosterArchiveView,
    AdminPosterRemoveImageView,
    AdminPosterBulkStatusView,
    AdminPosterBulkActionView,
    AdminPosterCsvExportView,
    AdminPricingDefaultsView,
    AdminGlobalPricingView,
    AdminBulkPricingActionView,
    AdminPosterPricingDetailView,
    CategoryListCreateView,
    CategoryDetailView,
    CollectionListCreateView,
    CollectionDetailView,
    CollectionSyncRuleView,
)

urlpatterns = [
    # -------------------------------------------------------------
    # Customer Storefront Routes (Public)[cite: 1]
    # -------------------------------------------------------------
    path('', PublicPosterListView.as_view(), name='public_posters_list'),
    path('public-categories/', PublicCategoryListView.as_view(), name='public_categories_list'),
    path('global-pricing/', PublicGlobalPricingView.as_view(), name='public_global_pricing'),
    path('calculate-price/', PublicCalculatePriceView.as_view(), name='public_calculate_price'),
    path('calculate-cart-pricing/', PublicCalculateCartPricingView.as_view(), name='public_calculate_cart_pricing'),
    path('<int:pk>/', PublicPosterDetailView.as_view(), name='public_poster_detail'),

    # -------------------------------------------------------------
    # Local Admin Panel Management Routes (IsMongoDBAdminAuthenticated)[cite: 1]
    # -------------------------------------------------------------
    path('manage/export.csv', AdminPosterCsvExportView.as_view(), name='admin_poster_export_csv'),
    path('manage/bulk-status/', AdminPosterBulkStatusView.as_view(), name='admin_poster_bulk_status'),
    path('manage/bulk-action/', AdminPosterBulkActionView.as_view(), name='admin_poster_bulk_action'),
    path('manage/bulk-pricing/', AdminBulkPricingActionView.as_view(), name='admin_poster_bulk_pricing'),
    path('manage/global-pricing/', AdminGlobalPricingView.as_view(), name='admin_global_pricing'),
    path('manage/pricing-defaults/', AdminPricingDefaultsView.as_view(), name='admin_pricing_defaults'),
    path('manage/', AdminPosterListCreateView.as_view(), name='admin_poster_manage_list_create'),
    path('manage/<int:pk>/', AdminPosterDetailView.as_view(), name='admin_poster_manage_detail'),
    path('manage/<int:pk>/pricing/', AdminPosterPricingDetailView.as_view(), name='admin_poster_pricing_detail'),
    path('manage/<int:pk>/duplicate/', AdminPosterDuplicateView.as_view(), name='admin_poster_duplicate'),
    path('manage/<int:pk>/archive/', AdminPosterArchiveView.as_view(), {'action': 'archive'}, name='admin_poster_archive'),
    path('manage/<int:pk>/activate/', AdminPosterArchiveView.as_view(), {'action': 'activate'}, name='admin_poster_activate'),
    path('manage/<int:pk>/image/', AdminPosterRemoveImageView.as_view(), name='admin_poster_remove_image'),

    # -------------------------------------------------------------
    # Category Management Routes (Admin)[cite: 1]
    # -------------------------------------------------------------
    path('categories/', CategoryListCreateView.as_view(), name='category-list'),
    path('categories/<int:pk>/', CategoryDetailView.as_view(), name='category-detail'),

    # -------------------------------------------------------------
    # Collection Management Routes (Admin)[cite: 1]
    # -------------------------------------------------------------
    path('collections/', CollectionListCreateView.as_view(), name='collection-list'),
    path('collections/<int:pk>/', CollectionDetailView.as_view(), name='collection-detail'),
    path('collections/<int:pk>/sync/', CollectionSyncRuleView.as_view(), name='collection-sync-rule'),
]
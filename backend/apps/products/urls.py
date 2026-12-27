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
from .extended_views import (
    PublicPricingProfilesView,
    PublicMaterialsListView,
    PublicPosterPurchaseOptionsView,
    PublicCollectionListView,
    PublicCollectionDetailView,
    AdminPricingProfileListCreateView,
    AdminPricingProfileDetailView,
    AdminPricingProfileDuplicateView,
    AdminPricingProfileAssignProductsView,
    AdminFrameTypeListCreateView,
    AdminMaterialListCreateView,
    AdminMaterialDetailView,
    AdminPosterCustomOptionsView,
    AdminPosterCustomOptionDetailView,
    AdminCategoryProductsView,
)

urlpatterns = [
    # -------------------------------------------------------------
    # Customer Storefront Routes (Public)
    # -------------------------------------------------------------
    path('', PublicPosterListView.as_view(), name='public_posters_list'),
    path('public-categories/', PublicCategoryListView.as_view(), name='public_categories_list'),
    path('public-collections/', PublicCollectionListView.as_view(), name='public_collections_list'),
    path('public-collections/<str:identifier>/', PublicCollectionDetailView.as_view(), name='public_collection_detail'),
    path('materials/', PublicMaterialsListView.as_view(), name='public_materials_list'),
    path('pricing-profiles/', PublicPricingProfilesView.as_view(), name='public_pricing_profiles'),
    path('global-pricing/', PublicGlobalPricingView.as_view(), name='public_global_pricing'),
    path('calculate-price/', PublicCalculatePriceView.as_view(), name='public_calculate_price'),
    path('calculate-cart-pricing/', PublicCalculateCartPricingView.as_view(), name='public_calculate_cart_pricing'),
    path('<int:pk>/purchase-options/', PublicPosterPurchaseOptionsView.as_view(), name='public_poster_purchase_options'),
    path('<int:pk>/', PublicPosterDetailView.as_view(), name='public_poster_detail'),

    # -------------------------------------------------------------
    # Local Admin Panel Management Routes (IsMongoDBAdminAuthenticated)
    # -------------------------------------------------------------
    path('manage/export.csv', AdminPosterCsvExportView.as_view(), name='admin_poster_export_csv'),
    path('manage/bulk-status/', AdminPosterBulkStatusView.as_view(), name='admin_poster_bulk_status'),
    path('manage/bulk-action/', AdminPosterBulkActionView.as_view(), name='admin_poster_bulk_action'),
    path('manage/bulk-pricing/', AdminBulkPricingActionView.as_view(), name='admin_poster_bulk_pricing'),
    path('manage/global-pricing/', AdminGlobalPricingView.as_view(), name='admin_global_pricing'),
    path('manage/pricing-defaults/', AdminPricingDefaultsView.as_view(), name='admin_pricing_defaults'),
    path('manage/pricing-profiles/', AdminPricingProfileListCreateView.as_view(), name='admin_pricing_profiles_list_create'),
    path('manage/pricing-profiles/<int:pk>/', AdminPricingProfileDetailView.as_view(), name='admin_pricing_profile_detail'),
    path('manage/pricing-profiles/<int:pk>/duplicate/', AdminPricingProfileDuplicateView.as_view(), name='admin_pricing_profile_duplicate'),
    path('manage/pricing-profiles/<int:pk>/assign-products/', AdminPricingProfileAssignProductsView.as_view(), name='admin_pricing_profile_assign_products'),
    path('manage/frame-types/', AdminFrameTypeListCreateView.as_view(), name='admin_frame_types_list_create'),
    path('manage/materials/', AdminMaterialListCreateView.as_view(), name='admin_materials_list_create'),
    path('manage/materials/<int:pk>/', AdminMaterialDetailView.as_view(), name='admin_material_detail'),
    path('manage/', AdminPosterListCreateView.as_view(), name='admin_poster_manage_list_create'),
    path('manage/<int:pk>/', AdminPosterDetailView.as_view(), name='admin_poster_manage_detail'),
    path('manage/<int:pk>/pricing/', AdminPosterPricingDetailView.as_view(), name='admin_poster_pricing_detail'),
    path('manage/<int:pk>/custom-options/', AdminPosterCustomOptionsView.as_view(), name='admin_poster_custom_options'),
    path('manage/<int:pk>/custom-options/<int:opt_id>/', AdminPosterCustomOptionDetailView.as_view(), name='admin_poster_custom_option_detail'),
    path('manage/<int:pk>/duplicate/', AdminPosterDuplicateView.as_view(), name='admin_poster_duplicate'),
    path('manage/<int:pk>/archive/', AdminPosterArchiveView.as_view(), {'action': 'archive'}, name='admin_poster_archive'),
    path('manage/<int:pk>/activate/', AdminPosterArchiveView.as_view(), {'action': 'activate'}, name='admin_poster_activate'),
    path('manage/<int:pk>/image/', AdminPosterRemoveImageView.as_view(), name='admin_poster_remove_image'),

    # -------------------------------------------------------------
    # Category Management Routes (Admin)
    # -------------------------------------------------------------
    path('categories/', CategoryListCreateView.as_view(), name='category-list'),
    path('categories/<int:pk>/', CategoryDetailView.as_view(), name='category-detail'),
    path('categories/<int:pk>/products/', AdminCategoryProductsView.as_view(), name='category-products'),

    # -------------------------------------------------------------
    # Collection Management Routes (Admin)
    # -------------------------------------------------------------
    path('collections/', CollectionListCreateView.as_view(), name='collection-list'),
    path('collections/<int:pk>/', CollectionDetailView.as_view(), name='collection-detail'),
    path('collections/<int:pk>/sync/', CollectionSyncRuleView.as_view(), name='collection-sync-rule'),
]
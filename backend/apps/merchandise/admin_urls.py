from django.urls import path
from .views import (
    AdminHomepageConfigView,
    AdminMerchandiseCategoryDetailView,
    AdminMerchandiseCategoryListCreateView,
    AdminMerchandiseImageDetailView,
    AdminMerchandiseImageUploadView,
    AdminMerchandiseProductDetailView,
    AdminMerchandiseProductListCreateView,
    AdminMerchandiseStockAdjustView,
    AdminMerchandiseVariantDetailView,
    AdminMerchandiseVariantListCreateView,
)

urlpatterns = [
    path('categories/', AdminMerchandiseCategoryListCreateView.as_view(), name='admin_merch_categories'),
    path('categories/<int:pk>/', AdminMerchandiseCategoryDetailView.as_view(), name='admin_merch_category_detail'),
    path('products/', AdminMerchandiseProductListCreateView.as_view(), name='admin_merch_products'),
    path('products/<int:pk>/', AdminMerchandiseProductDetailView.as_view(), name='admin_merch_product_detail'),
    path('products/<int:pk>/images/', AdminMerchandiseImageUploadView.as_view(), name='admin_merch_image_upload'),
    path('products/<int:pk>/images/<int:img_id>/', AdminMerchandiseImageDetailView.as_view(), name='admin_merch_image_detail'),
    path('products/<int:pk>/variants/', AdminMerchandiseVariantListCreateView.as_view(), name='admin_merch_variants'),
    path('products/<int:pk>/variants/<int:var_id>/', AdminMerchandiseVariantDetailView.as_view(), name='admin_merch_variant_detail'),
    path('products/<int:pk>/stock/', AdminMerchandiseStockAdjustView.as_view(), name='admin_merch_stock_adjust'),
    path('homepage-config/', AdminHomepageConfigView.as_view(), name='admin_homepage_config'),
]

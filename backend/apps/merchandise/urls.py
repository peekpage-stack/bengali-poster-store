from django.urls import path
from .views import (
    PublicMerchandiseCalculatePriceView,
    PublicMerchandiseCategoryDetailView,
    PublicMerchandiseCategoryListView,
    PublicMerchandiseProductDetailView,
    PublicMerchandiseProductListView,
)

urlpatterns = [
    path('categories/', PublicMerchandiseCategoryListView.as_view(), name='public_merch_categories'),
    path('categories/<slug:slug>/', PublicMerchandiseCategoryDetailView.as_view(), name='public_merch_category_detail'),
    path('calculate-price/', PublicMerchandiseCalculatePriceView.as_view(), name='public_merch_calculate_price'),
    path('products/', PublicMerchandiseProductListView.as_view(), name='public_merch_products'),
    path('products/<str:slug>/', PublicMerchandiseProductDetailView.as_view(), name='public_merch_product_detail'),
]

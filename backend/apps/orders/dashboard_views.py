"""
Admin Dashboard Analytics Views
-------------------------------
Aggregates key sales numbers, fulfillment statistics, and inventory warnings
for the local React admin panel[cite: 1].
"""

from decimal import Decimal
from django.db.models import Sum
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .models import Order
from apps.products.models import Poster
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated


class AdminDashboardStatsView(APIView):
    """
    GET /api/orders/admin/dashboard-stats/[cite: 1]
    Calculates summary metrics:
    - Gross revenue across valid orders[cite: 1]
    - Total order counts[cite: 1]
    - Pending fulfillment counts[cite: 1]
    - Delivered order counts[cite: 1]
    - Low-stock inventory warnings (stock <= 5)[cite: 1]
    - 5 most recent orders for live feed[cite: 1]
    """
    # Disable DRF's global SimpleJWT authenticator — this endpoint uses
    # the custom MongoDB-based IsMongoDBAdminAuthenticated permission instead.
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        # 1. Total revenue from orders that were not cancelled[cite: 1]
        revenue_data = Order.objects.filter(
            status__in=['PROCESSING', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED']
        ).aggregate(total=Sum('total_amount'))
        total_revenue = revenue_data['total'] or Decimal('0.00')

        # 2. Volume metrics by fulfillment status[cite: 1]
        total_orders = Order.objects.count()
        pending_orders = Order.objects.filter(status='PROCESSING').count()
        shipped_orders = Order.objects.filter(status__in=['SHIPPED', 'OUT_FOR_DELIVERY']).count()
        delivered_orders = Order.objects.filter(status='DELIVERED').count()
        cancelled_orders = Order.objects.filter(status='CANCELLED').count()

        # 3. Low stock alert items (threshold: 5 units or fewer)[cite: 1]
        low_stock_qs = Poster.objects.filter(stock__lte=5, is_active=True).values(
            'id', 'title', 'bengali_title', 'stock', 'base_price'
        )

        # 4. Recent orders feed[cite: 1]
        recent_orders = Order.objects.order_by('-created_at')[:5].values(
            'id', 'full_name', 'phone', 'total_amount', 'status', 'created_at'
        )

        return Response({
            'total_revenue': float(total_revenue),
            'total_orders': total_orders,
            'pending_orders': pending_orders,
            'shipped_orders': shipped_orders,
            'delivered_orders': delivered_orders,
            'cancelled_orders': cancelled_orders,
            'low_stock_count': low_stock_qs.count(),
            'low_stock_items': list(low_stock_qs),
            'recent_orders': list(recent_orders),
        }, status=status.HTTP_200_OK)
"""
Order Processing and Management Views
-------------------------------------
Handles:
1. Concurrency-safe customer checkout with select_for_update() row locks[cite: 1].
2. Customer order tracking and purchase history[cite: 1].
3. Administrative order views and fulfillment patch updates[cite: 1].
"""

from datetime import datetime, timezone
from django.db import transaction
from rest_framework.views import APIView
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import Order, OrderItem
from .serializers import (
    OrderSerializer,
    CreateOrderSerializer,
)
from apps.products.models import Poster
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from apps.admin_auth.mongo import get_admin_logs_collection


class CustomerOrderCreateView(APIView):
    """
    POST /api/orders/checkout/[cite: 1]
    Atomic checkout endpoint. Locks database rows for each ordered product,
    verifies stock availability, decrements inventory, and creates the order record[cite: 1].
    """
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = CreateOrderSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        items_data = data['items']

        calculated_total = 0
        poster_instances = []

        # Step 1: Concurrency-safe inventory lock and verification[cite: 1]
        for item in items_data:
            # select_for_update locks the matching product row until the transaction commits[cite: 1]
            poster = Poster.objects.select_for_update().filter(
                id=item['poster_id'],
                is_active=True
            ).first()

            if not poster:
                return Response(
                    {'error': f"Product ID {item['poster_id']} is no longer available."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if poster.stock < item['quantity']:
                return Response(
                    {
                        'error': (
                            f"Insufficient stock for '{poster.title}'. "
                            f"Requested: {item['quantity']}, Available: {poster.stock}."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Accumulate total and stage stock deduction
            line_subtotal = item['price'] * item['quantity']
            calculated_total += line_subtotal
            poster.stock -= item['quantity']
            poster_instances.append((poster, item))

        # Step 2: Persist decremented stock levels to PostgreSQL[cite: 1]
        for poster, _ in poster_instances:
            poster.save()

        # Step 3: Create parent Order[cite: 1]
        order = Order.objects.create(
            user=request.user,
            full_name=data['full_name'],
            phone=data['phone'],
            address=data['address'],
            city=data['city'],
            pincode=data['pincode'],
            total_amount=calculated_total,
            status='PROCESSING'
        )

        # Step 4: Create OrderItem records[cite: 1]
        for poster, item_details in poster_instances:
            OrderItem.objects.create(
                order=order,
                poster=poster,
                size=item_details['size'],
                frame_type=item_details['frame_type'],
                price=item_details['price'],
                quantity=item_details['quantity']
            )

        return Response(
            OrderSerializer(order).data,
            status=status.HTTP_201_CREATED
        )


class CustomerOrderListView(generics.ListAPIView):
    """
    GET /api/orders/my-orders/[cite: 1]
    Returns all previous and active orders belonging to the authenticated customer[cite: 1].
    """
    permission_classes = [IsAuthenticated]
    serializer_class = OrderSerializer

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).order_by('-created_at')


class AdminOrderListView(generics.ListAPIView):
    """
    GET /api/orders/admin/orders/[cite: 1]
    Lists all store orders for administration, filtering, and fulfillment triage[cite: 1].
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = OrderSerializer

    def get_queryset(self):
        queryset = Order.objects.all().order_by('-created_at')
        status_filter = self.request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        return queryset


class AdminOrderUpdateDeliveryView(APIView):
    """
    PATCH /api/orders/admin/orders/<id>/delivery/[cite: 1]
    Allows administrators to update courier names, tracking IDs, and fulfillment status[cite: 1].
    Records updates to MongoDB audit logs[cite: 1].
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        order = Order.objects.filter(pk=pk).first()
        if not order:
            return Response(
                {'error': f"Order #{pk} not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        # Update editable delivery parameters[cite: 1]
        order.status = request.data.get('status', order.status)
        order.courier_name = request.data.get('courier_name', order.courier_name)
        order.tracking_number = request.data.get('tracking_number', order.tracking_number)
        order.delivery_notes = request.data.get('delivery_notes', order.delivery_notes)
        order.save()

        # Audit log the modification in MongoDB[cite: 1]
        try:
            logs_col = get_admin_logs_collection()
            admin_user = getattr(request, 'admin_user', {})
            admin_username = admin_user.get('username', 'admin')

            logs_col.insert_one({
                'admin': admin_username,
                'action': 'UPDATE_DELIVERY_TRACKING',
                'order_id': order.id,
                'new_status': order.status,
                'courier_name': order.courier_name,
                'tracking_number': order.tracking_number,
                'timestamp': datetime.now(timezone.utc),
                'ip': request.META.get('REMOTE_ADDR')
            })
        except Exception:
            pass

        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)
"""
Poster Catalog & Management Views
---------------------------------
Provides:
1. Public views (AllowAny): Filtered listing and detail retrieval for the customer storefront[cite: 1].
2. Admin management views (IsMongoDBAdminAuthenticated): Full CRUD with MultiPartParser[cite: 1].
"""

from rest_framework import generics, filters
from rest_framework.permissions import AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework import status

from .models import Poster
from .serializers import PosterSerializer
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from apps.admin_auth.mongo import get_admin_logs_collection
from datetime import datetime, timezone


# -----------------------------------------------------------------------------
# Public Storefront Endpoints (Unrestricted access for guests and customers)[cite: 1]
# -----------------------------------------------------------------------------

class PublicPosterListView(generics.ListAPIView):
    """
    GET /api/products/[cite: 1]
    Lists all active posters. Supports category filtering and search queries[cite: 1].
    """
    permission_classes = [AllowAny]
    serializer_class = PosterSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'bengali_title', 'description', 'category']
    ordering_fields = ['base_price', 'created_at', 'stock']
    ordering = ['-created_at']

    def get_queryset(self):
        """
        Filters to show only active products[cite: 1], with optional category filtering via query params.
        """
        queryset = Poster.objects.filter(is_active=True)
        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category=category)
        return queryset


class PublicPosterDetailView(generics.RetrieveAPIView):
    """
    GET /api/products/<id>/[cite: 1]
    Retrieves full details of an individual active poster for the product page[cite: 1].
    """
    permission_classes = [AllowAny]
    serializer_class = PosterSerializer
    queryset = Poster.objects.filter(is_active=True)


# -----------------------------------------------------------------------------
# Admin Management Endpoints (Secured via MongoDB Atlas token validation)[cite: 1]
# -----------------------------------------------------------------------------

class AdminPosterListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/products/manage/  -> List all posters (including inactive)[cite: 1]
    POST /api/products/manage/  -> Upload 1 poster image, set price, stock, titles[cite: 1]
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PosterSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    queryset = Poster.objects.all().order_by('-created_at')

    def perform_create(self, serializer):
        poster = serializer.save()

        # Audit log the creation in MongoDB
        try:
            logs_col = get_admin_logs_collection()
            admin_username = self.request.admin_user.get('username', 'admin')
            logs_col.insert_one({
                'admin': admin_username,
                'action': 'CREATE_POSTER',
                'poster_id': poster.id,
                'poster_title': poster.title,
                'timestamp': datetime.now(timezone.utc),
                'ip': self.request.META.get('REMOTE_ADDR')
            })
        except Exception:
            pass  # Avoid failing the product creation if the audit logging encounters an issue


class AdminPosterDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/products/manage/<id>/ -> Fetch full product record
    PATCH  /api/products/manage/<id>/ -> Partial update (e.g. adjust stock, change base price, toggle is_active)[cite: 1]
    PUT    /api/products/manage/<id>/ -> Complete replacement
    DELETE /api/products/manage/<id>/ -> Delete poster from catalog
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PosterSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    queryset = Poster.objects.all()

    def perform_update(self, serializer):
        poster = serializer.save()

        # Audit log update in MongoDB
        try:
            logs_col = get_admin_logs_collection()
            admin_username = self.request.admin_user.get('username', 'admin')
            logs_col.insert_one({
                'admin': admin_username,
                'action': 'UPDATE_POSTER',
                'poster_id': poster.id,
                'poster_title': poster.title,
                'timestamp': datetime.now(timezone.utc),
                'ip': self.request.META.get('REMOTE_ADDR')
            })
        except Exception:
            pass

    def perform_destroy(self, instance):
        poster_id = instance.id
        poster_title = instance.title
        instance.delete()

        # Audit log deletion in MongoDB
        try:
            logs_col = get_admin_logs_collection()
            admin_username = self.request.admin_user.get('username', 'admin')
            logs_col.insert_one({
                'admin': admin_username,
                'action': 'DELETE_POSTER',
                'poster_id': poster_id,
                'poster_title': poster_title,
                'timestamp': datetime.now(timezone.utc),
                'ip': self.request.META.get('REMOTE_ADDR')
            })
        except Exception:
            pass
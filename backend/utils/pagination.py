"""
Standardized Pagination Helper
------------------------------
Provides responsive page-splitting pagination for product catalogs and
order fulfillment management tables[cite: 1].
"""

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardResultsPagination(PageNumberPagination):
    """
    Pagination class delivering structured metadata alongside paginated record sets:
    - Default page size: 12 items (optimized for 3-column / 4-column poster grid displays)
    - Allows client overriding via '?page_size=' up to 100 items per request
    """
    page_size = 12
    page_size_query_param = 'page_size'
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            'count': self.page.paginator.count,
            'total_pages': self.page.paginator.num_pages,
            'current_page': self.page.number,
            'page_size': self.get_page_size(self.request),
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
            'results': data
        })
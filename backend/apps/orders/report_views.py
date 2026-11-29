"""
Admin Reports & Export API Views
--------------------------------
Mounted at /api/admin-portal/reports/
"""

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from .dashboard_views import DashboardDateRangeSerializer
from .services.reports import REPORT_TYPES, build_report
from .services.report_exports import (
    export_report_csv,
    export_report_xlsx,
    export_report_pdf,
)


@method_decorator(never_cache, name='dispatch')
class AdminReportDataView(APIView):
    """
    GET /api/admin-portal/reports/?type=sales&start_date=...&end_date=...
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        report_type = (request.query_params.get('type') or 'sales').strip().lower()
        if report_type not in REPORT_TYPES:
            return Response(
                {'error': f"Unsupported report type '{report_type}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        date_serializer = DashboardDateRangeSerializer(data=request.query_params)
        date_serializer.is_valid(raise_exception=True)
        dates = date_serializer.validated_data

        report = build_report(
            report_type=report_type,
            start_date=dates.get('start_date'),
            end_date=dates.get('end_date'),
        )
        return Response(report, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminReportExportView(APIView):
    """
    GET /api/admin-portal/reports/export/?type=sales&format=csv|xlsx|pdf&start_date=...&end_date=...
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def perform_content_negotiation(self, request, force=False):
        # Bypass DRF's ?format= renderer check so ?format=csv|xlsx|pdf passes through
        renderers = self.get_renderers()
        return (renderers[0], renderers[0].media_type)

    def get(self, request):
        report_type = (request.query_params.get('type') or 'sales').strip().lower()
        export_format = (request.query_params.get('export_format') or request.query_params.get('format') or 'csv').strip().lower()

        if report_type not in REPORT_TYPES:
            return Response(
                {'error': f"Unsupported report type '{report_type}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if export_format not in ('csv', 'xlsx', 'pdf'):
            return Response(
                {'error': f"Unsupported export format '{export_format}'. Supported: csv, xlsx, pdf."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        date_serializer = DashboardDateRangeSerializer(data=request.query_params)
        date_serializer.is_valid(raise_exception=True)
        dates = date_serializer.validated_data

        report = build_report(
            report_type=report_type,
            start_date=dates.get('start_date'),
            end_date=dates.get('end_date'),
        )

        summary_items = [(card['label'], card['value']) for card in report.get('summary_cards', [])]
        columns = [(col['key'], col['label']) for col in report.get('columns', [])]

        common_kwargs = {
            'report_type': report['report_type'],
            'title': report['title'],
            'subtitle': report['subtitle'],
            'summary_items': summary_items,
            'columns': columns,
            'rows': report.get('rows', []),
            'disclaimer': report.get('disclaimer', ''),
        }

        if export_format == 'csv':
            return export_report_csv(**common_kwargs)
        if export_format == 'xlsx':
            return export_report_xlsx(**common_kwargs)
        return export_report_pdf(**common_kwargs)

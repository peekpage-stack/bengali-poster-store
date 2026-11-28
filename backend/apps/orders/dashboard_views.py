from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from .services.dashboard import build_dashboard_analytics


class DashboardDateRangeSerializer(serializers.Serializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)

    def validate(self, attrs):
        start_date = attrs.get('start_date')
        end_date = attrs.get('end_date')
        if (start_date is None) != (end_date is None):
            raise serializers.ValidationError(
                'Both start_date and end_date are required for a custom range.'
            )
        if start_date is None:
            return attrs
        if start_date > end_date:
            raise serializers.ValidationError(
                {'start_date': 'start_date must be on or before end_date.'}
            )
        if end_date > timezone.localdate():
            raise serializers.ValidationError(
                {'end_date': 'end_date cannot be in the future.'}
            )
        if (end_date - start_date).days + 1 > 3660:
            raise serializers.ValidationError(
                {'end_date': 'Date ranges cannot exceed 10 years.'}
            )
        return attrs


@method_decorator(never_cache, name='dispatch')
class AdminDashboardStatsView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        serializer = DashboardDateRangeSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        analytics = build_dashboard_analytics(
            start_date=values.get('start_date'),
            end_date=values.get('end_date'),
            request=request,
        )
        return Response(analytics)

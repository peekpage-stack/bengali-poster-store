"""
Customer Address Book Views
---------------------------
REST endpoints for authenticated customers to manage up to 3 saved addresses.
Strictly scoped to request.user (IDOR-safe 404) with row-locked max-3 enforcement.
"""

from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

import re

from utils.security_validation import sanitize_text

from .models import CustomerAddress, MAX_SAVED_ADDRESSES_PER_CUSTOMER, User


class CustomerAddressSerializer(serializers.ModelSerializer):
    formatted_address = serializers.SerializerMethodField()

    class Meta:
        model = CustomerAddress
        fields = [
            'id',
            'full_name',
            'phone',
            'alternate_phone',
            'house_flat',
            'street_area',
            'landmark',
            'city',
            'district',
            'state',
            'pincode',
            'country',
            'address_type',
            'is_default',
            'formatted_address',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'formatted_address', 'created_at', 'updated_at']

    def get_formatted_address(self, obj):
        return obj.format_full_address()

    def validate_full_name(self, value):
        cleaned = sanitize_text(value, max_length=200)
        if not cleaned:
            raise serializers.ValidationError('Full name is required.')
        return cleaned

    def validate_phone(self, value):
        cleaned = str(value or '').strip()
        if not re.fullmatch(r'(?:\+91[\s-]?)?[6-9]\d{9}', cleaned):
            raise serializers.ValidationError('Enter a valid Indian mobile number.')
        return cleaned

    def validate_alternate_phone(self, value):
        cleaned = str(value or '').strip()
        if not cleaned:
            return ''
        if not re.fullmatch(r'(?:\+91[\s-]?)?[6-9]\d{9}', cleaned):
            raise serializers.ValidationError('Enter a valid alternate mobile number.')
        return cleaned

    def validate_house_flat(self, value):
        return sanitize_text(value or '', max_length=200)

    def validate_street_area(self, value):
        cleaned = sanitize_text(value, max_length=500)
        if not cleaned:
            raise serializers.ValidationError('Street / Area is required.')
        return cleaned

    def validate_landmark(self, value):
        return sanitize_text(value or '', max_length=200)

    def validate_city(self, value):
        cleaned = sanitize_text(value, max_length=100)
        if not cleaned:
            raise serializers.ValidationError('City is required.')
        return cleaned

    def validate_district(self, value):
        return sanitize_text(value or '', max_length=100)

    def validate_state(self, value):
        cleaned = sanitize_text(value, max_length=100)
        if not cleaned:
            raise serializers.ValidationError('State is required.')
        return cleaned

    def validate_pincode(self, value):
        cleaned = str(value or '').strip()
        if not re.fullmatch(r'[1-9]\d{5}', cleaned):
            raise serializers.ValidationError('Enter a valid 6-digit Indian PIN code.')
        return cleaned

    def validate_country(self, value):
        cleaned = sanitize_text(value or 'India', max_length=60)
        return cleaned or 'India'


def find_matching_address(user, cleaned_data):
    """Returns an existing saved address if all core fields match (prevents duplicates)."""
    return CustomerAddress.objects.filter(
        user=user,
        full_name__iexact=cleaned_data.get('full_name', '').strip(),
        phone=cleaned_data.get('phone', '').strip(),
        house_flat__iexact=cleaned_data.get('house_flat', '').strip(),
        street_area__iexact=cleaned_data.get('street_area', '').strip(),
        city__iexact=cleaned_data.get('city', '').strip(),
        state__iexact=cleaned_data.get('state', '').strip(),
        pincode=cleaned_data.get('pincode', '').strip(),
    ).first()


@method_decorator(never_cache, name='dispatch')
class CustomerAddressListCreateView(APIView):
    """
    GET  /api/auth/addresses/ — List customer's saved addresses (max 3).
    POST /api/auth/addresses/ — Create a new saved address (hard backend limit of 3).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        addrs = CustomerAddress.objects.filter(user=request.user).order_by('-is_default', '-updated_at', '-id')
        return Response({
            'results': CustomerAddressSerializer(addrs, many=True).data,
            'count': addrs.count(),
            'max_limit': MAX_SAVED_ADDRESSES_PER_CUSTOMER,
        }, status=status.HTTP_200_OK)

    @transaction.atomic
    def post(self, request):
        serializer = CustomerAddressSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Lock user row to guarantee hard max-3 enforcement under concurrent requests
        User.objects.select_for_update().get(pk=request.user.pk)
        data = serializer.validated_data

        # Prevent exact duplicate creation
        existing = find_matching_address(request.user, data)
        if existing:
            if data.get('is_default') and not existing.is_default:
                CustomerAddress.objects.filter(user=request.user, is_default=True).update(is_default=False)
                existing.is_default = True
                existing.save(update_fields=['is_default', 'updated_at'])
            return Response(
                {
                    **CustomerAddressSerializer(existing).data,
                    'already_exists': True,
                    'message': 'This address is already saved in your address book.',
                },
                status=status.HTTP_200_OK,
            )

        current_count = CustomerAddress.objects.filter(user=request.user).count()
        if current_count >= MAX_SAVED_ADDRESSES_PER_CUSTOMER:
            return Response(
                {
                    'error': (
                        f'You can save a maximum of {MAX_SAVED_ADDRESSES_PER_CUSTOMER} addresses. '
                        'Please edit or delete an existing address before adding a new one.'
                    ),
                    'code': 'max_addresses_reached',
                    'max_limit': MAX_SAVED_ADDRESSES_PER_CUSTOMER,
                    'count': current_count,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        make_default = bool(data.get('is_default', False)) or current_count == 0
        if make_default:
            CustomerAddress.objects.filter(user=request.user, is_default=True).update(is_default=False)

        addr = CustomerAddress.objects.create(
            user=request.user,
            is_default=make_default,
            **{k: v for k, v in data.items() if k != 'is_default'},
        )
        return Response(CustomerAddressSerializer(addr).data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class CustomerAddressDetailView(APIView):
    """
    GET    /api/auth/addresses/<pk>/ — View a single saved address (owner only).
    PATCH  /api/auth/addresses/<pk>/ — Update saved address (never affects historical orders).
    DELETE /api/auth/addresses/<pk>/ — Delete saved address (never affects historical orders).
    """
    permission_classes = [IsAuthenticated]

    def _get_object(self, request, pk):
        return CustomerAddress.objects.filter(pk=pk, user=request.user).first()

    def get(self, request, pk):
        addr = self._get_object(request, pk)
        if not addr:
            return Response({'error': 'Address not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(CustomerAddressSerializer(addr).data, status=status.HTTP_200_OK)

    @transaction.atomic
    def patch(self, request, pk):
        return self._update(request, pk, partial=True)

    @transaction.atomic
    def put(self, request, pk):
        return self._update(request, pk, partial=False)

    def _update(self, request, pk, *, partial):
        addr = CustomerAddress.objects.select_for_update().filter(pk=pk, user=request.user).first()
        if not addr:
            return Response({'error': 'Address not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = CustomerAddressSerializer(addr, data=request.data, partial=partial)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        make_default = serializer.validated_data.get('is_default')
        if make_default is True:
            CustomerAddress.objects.filter(user=request.user, is_default=True).exclude(pk=addr.pk).update(is_default=False)

        updated = serializer.save()
        if not CustomerAddress.objects.filter(user=request.user, is_default=True).exists():
            updated.is_default = True
            updated.save(update_fields=['is_default', 'updated_at'])
        return Response(CustomerAddressSerializer(updated).data, status=status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, pk):
        addr = CustomerAddress.objects.select_for_update().filter(pk=pk, user=request.user).first()
        if not addr:
            return Response({'error': 'Address not found.'}, status=status.HTTP_404_NOT_FOUND)

        was_default = addr.is_default
        addr.delete()

        if was_default:
            next_addr = CustomerAddress.objects.filter(user=request.user).order_by('-updated_at', '-id').first()
            if next_addr:
                next_addr.is_default = True
                next_addr.save(update_fields=['is_default', 'updated_at'])

        return Response({'message': 'Saved address deleted successfully.'}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CustomerAddressSetDefaultView(APIView):
    """
    POST /api/auth/addresses/<pk>/set-default/
    """
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        addr = CustomerAddress.objects.select_for_update().filter(pk=pk, user=request.user).first()
        if not addr:
            return Response({'error': 'Address not found.'}, status=status.HTTP_404_NOT_FOUND)

        CustomerAddress.objects.filter(user=request.user, is_default=True).exclude(pk=addr.pk).update(is_default=False)
        if not addr.is_default:
            addr.is_default = True
            addr.save(update_fields=['is_default', 'updated_at'])
        return Response(CustomerAddressSerializer(addr).data, status=status.HTTP_200_OK)

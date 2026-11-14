"""
Customer Authentication & Profile Views
---------------------------------------
Exposes REST API endpoints for:
1. RegisterView: Registers new customers & immediately logs them in with JWTs[cite: 1].
2. LoginView: Authenticates existing customers via Email OR Phone + Password + CAPTCHA[cite: 1].
3. MeView: Returns the currently logged-in customer's profile details[cite: 1].
"""

from django.db.models import Q
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User
from .serializers import (
    CustomerRegisterSerializer,
    CustomerLoginSerializer,
    CustomerProfileSerializer
)


def get_tokens_for_user(user):
    """
    Helper function to generate SimpleJWT access and refresh tokens for a customer[cite: 1].
    """
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }


class RegisterView(APIView):
    """
    POST /api/auth/register/[cite: 1]
    Creates a new customer account in PostgreSQL and returns JWT tokens so the customer
    can proceed directly to checkout after clicking "Buy Now".
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CustomerRegisterSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            tokens = get_tokens_for_user(user)

            return Response({
                'message': 'Registration successful.',
                'user': CustomerProfileSerializer(user).data,
                'tokens': tokens
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LoginView(APIView):
    """
    POST /api/auth/login/[cite: 1]
    Authenticates a customer using either Email ID or Phone Number, Password, and CAPTCHA.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CustomerLoginSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        identifier = serializer.validated_data['identifier'].strip()
        password = serializer.validated_data['password']

        # Look up user by matching either Email (case-insensitive) or Phone Number
        user = User.objects.filter(
            Q(email__iexact=identifier) | Q(phone=identifier)
        ).first()

        # Verify user exists and password matches the stored hash
        if not user or not user.check_password(password):
            return Response(
                {'error': 'Invalid email/phone or password.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        if not user.is_active:
            return Response(
                {'error': 'This customer account has been deactivated.'},
                status=status.HTTP_403_FORBIDDEN
            )

        # Issue SimpleJWT tokens
        tokens = get_tokens_for_user(user)

        return Response({
            'message': 'Login successful.',
            'user': CustomerProfileSerializer(user).data,
            'tokens': tokens
        }, status=status.HTTP_200_OK)


class MeView(APIView):
    """
    GET /api/auth/me/[cite: 1]
    Returns the profile of the currently authenticated customer.
    Requires Header: 'Authorization: Bearer <access_token>'
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = CustomerProfileSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)
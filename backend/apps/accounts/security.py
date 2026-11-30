"""
Security Service for Customer Authentication (PostgreSQL/Django)
----------------------------------------------------------------
Provides rate-limiting, brute-force protection, progressive lockout,
timing-attack mitigation, and audit logging for customer accounts.

IMPORTANT:
This service is strictly for customer accounts. Admin portal authentication
uses an isolated MongoDB-based session system.
"""

import hashlib
import time
from datetime import datetime, timezone
from typing import Optional, Tuple
from django.conf import settings
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from apps.accounts.models import CustomerSecurityEvent

# Pre-computed dummy password hash used for constant-time comparisons
# when an account identifier does not exist in the database.
_DUMMY_PASSWORD_HASH = make_password('SecurityDummyPlaceholderValue@987654321!')

# Configuration Defaults (can be overridden in settings.py)
FAILED_ATTEMPT_LIMIT = getattr(settings, 'CUSTOMER_LOGIN_MAX_FAILED_ATTEMPTS', 5)
FAILED_ATTEMPT_WINDOW = getattr(settings, 'CUSTOMER_LOGIN_FAILED_WINDOW_SECONDS', 15 * 60)  # 15 minutes
INITIAL_LOCKOUT_DURATION = getattr(settings, 'CUSTOMER_LOGIN_INITIAL_LOCKOUT_SECONDS', 15 * 60)  # 15 minutes
LOCKOUT_MULTIPLIER = getattr(settings, 'CUSTOMER_LOGIN_LOCKOUT_MULTIPLIER', 2)
MAX_LOCKOUT_DURATION = getattr(settings, 'CUSTOMER_LOGIN_MAX_LOCKOUT_SECONDS', 24 * 60 * 60)  # 24 hours max

# IP-Level Safeguards to prevent distributed dictionary attacks across many accounts
IP_FAILED_LIMIT = getattr(settings, 'CUSTOMER_LOGIN_IP_MAX_FAILED_ATTEMPTS', 25)
IP_FAILED_WINDOW = getattr(settings, 'CUSTOMER_LOGIN_IP_WINDOW_SECONDS', 15 * 60)  # 15 minutes
IP_LOCKOUT_DURATION = getattr(settings, 'CUSTOMER_LOGIN_IP_LOCKOUT_SECONDS', 15 * 60)  # 15 minutes


class CustomerLoginSecurityService:
    """
    Comprehensive security manager for customer login operations.
    Handles rate-limiting counters, progressive lockout durations,
    timing-equalization, and audit event recording.
    """

    @staticmethod
    def normalize_identifier(identifier: Optional[str]) -> str:
        """
        Normalizes an email or phone number to prevent case/whitespace bypasses.
        """
        if not identifier:
            return ""
        ident = str(identifier).strip()
        if '@' in ident:
            # Email: lowercase full string
            return ident.lower()
        # Phone: strip spaces, dashes, parentheses
        return "".join(c for c in ident if c.isalnum() or c == '+')

    @staticmethod
    def get_client_ip(request) -> str:
        """
        Safely extracts the client IP address using the trusted proxy resolver.
        Prevents X-Forwarded-For spoofing when reverse proxy trust is not enabled.
        """
        from utils.rate_limiting.config import ClientIdentityResolver
        return ClientIdentityResolver.get_trusted_client_ip(request)

    @staticmethod
    def _hash_key_component(value: str) -> str:
        return hashlib.sha256(value.encode('utf-8')).hexdigest()

    @classmethod
    def _get_account_fail_count_key(cls, identifier: str) -> str:
        return f"cust_auth:fail_cnt:{cls._hash_key_component(identifier)}"

    @classmethod
    def _get_account_lockout_key(cls, identifier: str) -> str:
        return f"cust_auth:lockout:{cls._hash_key_component(identifier)}"

    @classmethod
    def _get_account_lockout_streak_key(cls, identifier: str) -> str:
        # Tracks how many times the account has been locked out consecutively for progressive penalty
        return f"cust_auth:streak:{cls._hash_key_component(identifier)}"

    @classmethod
    def _get_ip_fail_count_key(cls, ip: str) -> str:
        return f"cust_auth:ip_fail:{cls._hash_key_component(ip)}"

    @classmethod
    def _get_ip_lockout_key(cls, ip: str) -> str:
        return f"cust_auth:ip_lockout:{cls._hash_key_component(ip)}"

    @classmethod
    def check_login_permitted(cls, identifier: str, ip: str) -> Tuple[bool, Optional[str], int]:
        """
        Checks whether login is permitted for the given identifier and IP address.
        Returns:
            (is_permitted: bool, reason: Optional[str], retry_after_seconds: int)
        """
        norm_id = cls.normalize_identifier(identifier)
        now_ts = int(time.time())

        # 1. Check IP lockout first
        ip_lockout_expiry = cache.get(cls._get_ip_lockout_key(ip))
        if ip_lockout_expiry:
            remaining = int(ip_lockout_expiry) - now_ts
            if remaining > 0:
                return False, "IP_RATE_LIMITED", remaining
            else:
                cache.delete(cls._get_ip_lockout_key(ip))

        # 2. Check Account Lockout
        if norm_id:
            account_lockout_data = cache.get(cls._get_account_lockout_key(norm_id))
            if account_lockout_data:
                # account_lockout_data is stored as a dict: {'expiry': int, 'duration': int}
                expiry = account_lockout_data.get('expiry', 0)
                remaining = expiry - now_ts
                if remaining > 0:
                    return False, "ACCOUNT_LOCKED", remaining
                else:
                    # Lockout has naturally expired
                    cache.delete(cls._get_account_lockout_key(norm_id))
                    # Record expiration event
                    cls.log_security_event(
                        event_type='LOCKOUT_EXPIRED',
                        identifier=norm_id,
                        ip_address=ip,
                        details={"message": "Temporary lockout expired naturally"}
                    )

        return True, None, 0

    @classmethod
    def calculate_lockout_duration(cls, streak: int) -> int:
        """
        Calculates progressive lockout duration based on consecutive lockout streak.
        Streak 1: 15 mins (900s)
        Streak 2: 30 mins (1800s)
        Streak 3: 60 mins (3600s)
        Streak 4: 120 mins (7200s)
        Capped at MAX_LOCKOUT_DURATION (e.g. 24 hours).
        """
        if streak <= 1:
            return INITIAL_LOCKOUT_DURATION
        # Exponential backoff: initial * (multiplier ^ (streak - 1))
        duration = INITIAL_LOCKOUT_DURATION * (LOCKOUT_MULTIPLIER ** (streak - 1))
        return min(int(duration), MAX_LOCKOUT_DURATION)

    @classmethod
    def record_failed_attempt(
        cls,
        identifier: str,
        ip: str,
        user_agent: str = "",
        user=None
    ) -> Tuple[bool, int, int]:
        """
        Records a failed login attempt for both the account identifier and the IP address.
        Returns:
            (is_now_locked: bool, lockout_duration: int, attempts_remaining: int)
        """
        norm_id = cls.normalize_identifier(identifier)
        now_ts = int(time.time())

        # Update IP failure count
        ip_fail_key = cls._get_ip_fail_count_key(ip)
        try:
            ip_fails = cache.incr(ip_fail_key)
        except ValueError:
            cache.set(ip_fail_key, 1, timeout=IP_FAILED_WINDOW)
            ip_fails = 1

        if ip_fails >= IP_FAILED_LIMIT:
            # Trigger IP lockout
            cache.set(cls._get_ip_lockout_key(ip), now_ts + IP_LOCKOUT_DURATION, timeout=IP_LOCKOUT_DURATION)
            cls.log_security_event(
                event_type='SUSPICIOUS_ACTIVITY',
                identifier=norm_id or f"ip:{ip}",
                ip_address=ip,
                user_agent=user_agent,
                user=user,
                details={
                    "reason": "Exceeded maximum IP failed attempts",
                    "ip_fails": ip_fails,
                    "lockout_duration": IP_LOCKOUT_DURATION
                }
            )

        if not norm_id:
            return False, 0, 0

        # Update Account failure count
        account_fail_key = cls._get_account_fail_count_key(norm_id)
        try:
            account_fails = cache.incr(account_fail_key)
        except ValueError:
            cache.set(account_fail_key, 1, timeout=FAILED_ATTEMPT_WINDOW)
            account_fails = 1

        attempts_remaining = max(0, FAILED_ATTEMPT_LIMIT - account_fails)

        # Log failed attempt
        cls.log_security_event(
            event_type='LOGIN_FAILED',
            identifier=norm_id,
            ip_address=ip,
            user_agent=user_agent,
            user=user,
            details={
                "attempt_number": account_fails,
                "attempts_remaining": attempts_remaining,
            }
        )

        if account_fails >= FAILED_ATTEMPT_LIMIT:
            # Trigger Account Lockout
            streak_key = cls._get_account_lockout_streak_key(norm_id)
            try:
                streak = cache.incr(streak_key)
            except ValueError:
                # Streak expires after 24 hours of inactivity
                cache.set(streak_key, 1, timeout=24 * 3600)
                streak = 1

            duration = cls.calculate_lockout_duration(streak)
            expiry_ts = now_ts + duration

            lockout_data = {
                'expiry': expiry_ts,
                'duration': duration,
                'streak': streak,
                'locked_at': now_ts,
            }
            cache.set(cls._get_account_lockout_key(norm_id), lockout_data, timeout=duration)
            # Reset failure count so after expiry they get a fresh window of attempts
            cache.delete(account_fail_key)

            # Log lockout event
            cls.log_security_event(
                event_type='LOCKOUT_TRIGGERED',
                identifier=norm_id,
                ip_address=ip,
                user_agent=user_agent,
                user=user,
                details={
                    "lockout_duration_seconds": duration,
                    "lockout_streak": streak,
                    "lockout_expires_at": datetime.fromtimestamp(expiry_ts, tz=timezone.utc).isoformat(),
                    "total_failures_in_window": account_fails,
                }
            )

            return True, duration, 0

        return False, 0, attempts_remaining

    @classmethod
    def record_login_success(cls, identifier: str, ip: str, user_agent: str = "", user=None):
        """
        Clears failed attempt counters and lockout state upon valid authentication.
        """
        norm_id = cls.normalize_identifier(identifier)
        if norm_id:
            cache.delete(cls._get_account_fail_count_key(norm_id))
            cache.delete(cls._get_account_lockout_key(norm_id))
            # Consecutive lockout streak is reset on successful login
            cache.delete(cls._get_account_lockout_streak_key(norm_id))

        # Reset IP failure counter
        cache.delete(cls._get_ip_fail_count_key(ip))

        cls.log_security_event(
            event_type='LOGIN_SUCCESS',
            identifier=norm_id,
            ip_address=ip,
            user_agent=user_agent,
            user=user,
            details={"message": "Authentication successful"}
        )

    @classmethod
    def reset_account_lockout(cls, identifier: str, reason: str = "Password reset"):
        """
        Unlocks an account immediately (e.g. following a verified password reset).
        """
        norm_id = cls.normalize_identifier(identifier)
        if norm_id:
            cache.delete(cls._get_account_fail_count_key(norm_id))
            cache.delete(cls._get_account_lockout_key(norm_id))
            cache.delete(cls._get_account_lockout_streak_key(norm_id))

            cls.log_security_event(
                event_type='LOCKOUT_RESET',
                identifier=norm_id,
                details={"reason": reason}
            )

    @classmethod
    def execute_constant_time_dummy_check(cls, candidate_password: str):
        """
        Runs check_password against a static pre-computed hash.
        Ensures execution timing is nearly identical regardless of whether
        the user account exists in the database.
        """
        try:
            check_password(candidate_password, _DUMMY_PASSWORD_HASH)
        except Exception:
            pass

    @classmethod
    def log_security_event(
        cls,
        event_type: str,
        identifier: str,
        ip_address: Optional[str] = None,
        user_agent: str = "",
        user=None,
        details: Optional[dict] = None
    ):
        """
        Creates a CustomerSecurityEvent record in PostgreSQL.
        Strictly sanitizes details to guarantee passwords, tokens, or OTPs
        are NEVER stored.
        """
        clean_details = {}
        if details:
            # Sensitive key blacklist
            forbidden_keys = {'password', 'new_password', 'old_password', 'token', 'otp', 'code', 'secret'}
            for k, v in details.items():
                if k.lower() not in forbidden_keys:
                    clean_details[k] = v

        try:
            # In case user object is provided but not saved or invalid
            User = get_user_model()
            user_obj = user if isinstance(user, User) and user.pk else None

            CustomerSecurityEvent.objects.create(
                event_type=event_type,
                identifier=identifier[:255] if identifier else "unknown",
                user=user_obj,
                ip_address=ip_address,
                user_agent=user_agent[:500] if user_agent else "",
                details=clean_details
            )
        except Exception:
            # Ensure DB logging failures do not interrupt primary authentication flow
            pass

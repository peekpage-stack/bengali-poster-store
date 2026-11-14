"""
CAPTCHA Verification Utility
----------------------------
Validates client-side verification challenges and anti-bot tokens submitted
during customer registration and login flows[cite: 1].
Supports Google reCAPTCHA (when configured) with fallback validation
for development and testing[cite: 1].
"""

import os
import requests


def verify_captcha(captcha_token, remote_ip=None):
    """
    Validates a CAPTCHA response token[cite: 1].

    Parameters:
    - captcha_token (str): The response token submitted by the React frontend.
    - remote_ip (str, optional): The customer's IP address.

    Returns:
    - bool: True if the verification challenge succeeds, False otherwise.
    """
    if not captcha_token:
        return False

    # Check for configured Google reCAPTCHA secret key in environment variables
    secret_key = os.getenv('RECAPTCHA_SECRET_KEY')

    # Development / Testing Mode: If no secret key is configured,
    # accept non-empty tokens or mock test values
    if not secret_key:
        return len(str(captcha_token).strip()) > 0

    # Production Mode: Validate token directly against Google reCAPTCHA API
    try:
        payload = {
            'secret': secret_key,
            'response': captcha_token,
        }
        if remote_ip:
            payload['remoteip'] = remote_ip

        response = requests.post(
            'https://www.google.com/recaptcha/api/siteverify',
            data=payload,
            timeout=5
        )
        result = response.json()
        return result.get('success', False)

    except requests.RequestException:
        # Fails closed on network or API connection errors
        return False
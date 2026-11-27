"""Google OpenID Connect helpers for 70Scholar's server-side sign-in.

No Google token is persisted. The app owns the short-lived browser-bound state,
PKCE verifier, account linking and sessions; Google's maintained library verifies
ID-token signatures, issuer, audience and lifetime. A configured, fixed HTTPS
redirect URI is supplied by the server, never derived from a request Host header.
"""
from __future__ import annotations
import base64
import hashlib
import re
import secrets
from urllib.parse import urlencode, urlparse

AUTHORIZATION_ENDPOINT = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_ENDPOINT = 'https://oauth2.googleapis.com/token'


class GoogleSignInError(Exception):
    """A generic, non-secret failure suitable for the server to handle."""


def valid_client_settings(client_id: str, client_secret: str) -> bool:
    return bool(client_id and client_secret and len(client_id) <= 255 and
                re.fullmatch(r'[A-Za-z0-9._-]+\.apps\.googleusercontent\.com', client_id) and
                len(client_secret) <= 512 and not any(ch.isspace() or ord(ch) < 32 for ch in client_secret))


def new_pkce_verifier() -> str:
    return secrets.token_urlsafe(48)


def authorization_url(client_id: str, redirect_uri: str, state: str, nonce: str, verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')
    return AUTHORIZATION_ENDPOINT + '?' + urlencode({
        'client_id': client_id, 'redirect_uri': redirect_uri, 'response_type': 'code',
        'scope': 'openid email profile', 'state': state, 'nonce': nonce,
        'code_challenge': challenge, 'code_challenge_method': 'S256',
        # No offline access: no refresh token, and no Google API access is needed.
        'access_type': 'online',
    })


def normalize_verified_claims(claims, *, expected_nonce: str, client_id: str):
    """Validate application-specific requirements after cryptographic verification."""
    if not isinstance(claims, dict):
        raise GoogleSignInError('Invalid identity')
    aud, azp = claims.get('aud'), claims.get('azp')
    if (aud != client_id or (azp is not None and azp != client_id) or
            claims.get('iss') not in ('accounts.google.com','https://accounts.google.com')):
        raise GoogleSignInError('Invalid identity')
    nonce = claims.get('nonce')
    if (not isinstance(nonce, str) or not nonce.isascii() or
            not secrets.compare_digest(nonce, expected_nonce)):
        raise GoogleSignInError('Invalid identity')
    subject = claims.get('sub')
    raw_email = claims.get('email')
    if (not isinstance(subject, str) or not 1 <= len(subject) <= 255 or not subject.isascii() or
            any(ord(ch) < 33 or ord(ch) > 126 for ch in subject) or
            not isinstance(raw_email, str) or claims.get('email_verified') is not True):
        raise GoogleSignInError('Invalid identity')
    email = raw_email.strip().lower()
    if len(email) > 180 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise GoogleSignInError('Invalid identity')
    raw_name = claims.get('name') if isinstance(claims.get('name'), str) else ''
    name = re.sub(r'[\x00-\x1f\x7f]', '', raw_name).strip()[:120]
    if len(name) < 2:
        name = 'Google user'
    # email_verified is Google's assertion, not proof that this app has delivered
    # a message to that mailbox. Never infer current ownership of third-party
    # email addresses and never use email alone to link an existing account.
    return {'subject': subject, 'email': email, 'name': name}


def exchange_and_verify(code: str, verifier: str, expected_nonce: str, *, client_id: str,
                        client_secret: str, redirect_uri: str):
    """Exchange an authorization code and verify the signed ID token.

    Fixed Google endpoints, TLS, redirects disabled, bounded waits, and generic
    exceptions prevent credentials, authorization codes or tokens entering logs.
    """
    try:
        import requests
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2 import id_token

        class ShortTimeoutGoogleRequest(GoogleRequest):
            def __call__(self, url, method='GET', body=None, headers=None, timeout=8, **kwargs):
                parsed = urlparse(url)
                if parsed.scheme != 'https' or parsed.hostname not in ('www.googleapis.com', 'oauth2.googleapis.com'):
                    raise GoogleSignInError('Invalid certificate endpoint')
                kwargs['allow_redirects'] = False
                return super().__call__(url, method=method, body=body, headers=headers, timeout=8, **kwargs)

        response = requests.post(TOKEN_ENDPOINT, data={
            'code': code, 'client_id': client_id, 'client_secret': client_secret,
            'redirect_uri': redirect_uri, 'grant_type': 'authorization_code',
            'code_verifier': verifier,
        }, headers={'Accept':'application/json'}, timeout=(5, 10), allow_redirects=False)
        if response.status_code != 200 or len(response.content) > 65536:
            raise GoogleSignInError('Google sign-in unavailable')
        payload = response.json()
        encoded = payload.get('id_token') if isinstance(payload, dict) else None
        if not isinstance(encoded, str) or not 1 <= len(encoded) <= 16384:
            raise GoogleSignInError('Invalid identity')
        claims = id_token.verify_oauth2_token(encoded, ShortTimeoutGoogleRequest(), client_id,
                                               clock_skew_in_seconds=15)
        return normalize_verified_claims(dict(claims), expected_nonce=expected_nonce, client_id=client_id)
    except GoogleSignInError:
        raise
    except Exception as exc:
        # Do not echo/log provider exception text: it can include credentials,
        # one-time authorization codes, response bodies or user information.
        raise GoogleSignInError('Google sign-in unavailable') from exc

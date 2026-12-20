"""
auth.py — Supabase authentication helpers
- signup / login / logout / token refresh via Supabase Auth REST API
- JWT verification dependency for protected routes
"""

import httpx
import jwt
from jwt import PyJWKClient
from fastapi import HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import config
from logger import get_logger

log = get_logger("foodeals.auth")

_auth_headers = {
    "apikey": config.SUPABASE_ANON_KEY,
    "Content-Type": "application/json",
}

# Fetch Supabase's public keys to verify ES256 tokens
_jwks_client = PyJWKClient(f"{config.SUPABASE_URL}/auth/v1/.well-known/jwks.json")

security = HTTPBearer()


# ── Supabase Auth API calls ───────────────────────────────────────────────────

def supabase_signup(email: str, password: str) -> dict:
    resp = httpx.post(
        f"{config.SUPABASE_URL}/auth/v1/signup",
        headers=_auth_headers,
        json={"email": email, "password": password},
    )
    if resp.status_code not in (200, 201):
        log.warning(f"Signup failed for {email} — {resp.status_code}")
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("msg", "Signup failed"))
    log.info(f"New signup: {email}")
    return resp.json()


def supabase_login(email: str, password: str) -> dict:
    resp = httpx.post(
        f"{config.SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers=_auth_headers,
        json={"email": email, "password": password},
    )
    if resp.status_code != 200:
        log.warning(f"Failed login attempt for {email}")
        raise HTTPException(status_code=401, detail="Invalid email or password")
    log.info(f"Login: {email}")
    return resp.json()


def supabase_logout(access_token: str) -> None:
    httpx.post(
        f"{config.SUPABASE_URL}/auth/v1/logout",
        headers={**_auth_headers, "Authorization": f"Bearer {access_token}"},
    )
    log.info("User logged out")


def supabase_refresh(refresh_token: str) -> dict:
    resp = httpx.post(
        f"{config.SUPABASE_URL}/auth/v1/token?grant_type=refresh_token",
        headers=_auth_headers,
        json={"refresh_token": refresh_token},
    )
    if resp.status_code != 200:
        log.warning("Token refresh failed")
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    log.info("Token refreshed")
    return resp.json()


# ── JWT verification dependency ───────────────────────────────────────────────

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(security),
) -> dict:
    """FastAPI dependency — validates the Bearer JWT and returns the decoded payload."""
    token = credentials.credentials
    try:
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256", "HS256"],
            options={"verify_aud": False},
        )
        return payload
    except jwt.ExpiredSignatureError:
        log.warning("Rejected expired token")
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError:
        log.warning("Rejected invalid token")
        raise HTTPException(status_code=401, detail="Invalid token")

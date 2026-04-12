"""
auth.py — Supabase authentication helpers
- signup / login / logout / token refresh via Supabase Auth REST API
- JWT verification dependency for protected routes
"""

import os
import httpx
import jwt
from jwt import PyJWKClient
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL      = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")

_auth_headers = {
    "apikey": SUPABASE_ANON_KEY,
    "Content-Type": "application/json",
}

# Fetch Supabase's public keys to verify ES256 tokens
_jwks_client = PyJWKClient(f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json")

security = HTTPBearer()


# ── Supabase Auth API calls ───────────────────────────────────────────────────

def supabase_signup(email: str, password: str) -> dict:
    resp = httpx.post(
        f"{SUPABASE_URL}/auth/v1/signup",
        headers=_auth_headers,
        json={"email": email, "password": password},
    )
    if resp.status_code not in (200, 201):
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("msg", "Signup failed"))
    return resp.json()


def supabase_login(email: str, password: str) -> dict:
    resp = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers=_auth_headers,
        json={"email": email, "password": password},
    )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return resp.json()


def supabase_logout(access_token: str) -> None:
    httpx.post(
        f"{SUPABASE_URL}/auth/v1/logout",
        headers={**_auth_headers, "Authorization": f"Bearer {access_token}"},
    )


def supabase_refresh(refresh_token: str) -> dict:
    resp = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=refresh_token",
        headers=_auth_headers,
        json={"refresh_token": refresh_token},
    )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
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
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

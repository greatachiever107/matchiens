"""Authentication.
- Service key: Express -> engine (server-to-server). Never sent by the browser.
- Admin JWT: a Supabase user token whose app_metadata.role == 'admin' (set only via Supabase's
  service role / dashboard; users cannot edit app_metadata).
"""
from __future__ import annotations

import hmac

import jwt
from fastapi import Depends, Header, HTTPException, Request


def get_settings(request: Request):
    return request.app.state.settings


def require_service_key(request: Request, x_engine_key: str | None = Header(default=None)):
    s = request.app.state.settings
    if s.service_key is None:
        if s.is_production:
            raise HTTPException(503, "ENGINE_SERVICE_KEY is not configured.")
        return  # local development only
    if not x_engine_key or not hmac.compare_digest(x_engine_key, s.service_key):
        raise HTTPException(401, "Invalid or missing engine key.")


def _decode(token: str, s) -> dict:
    if s.supabase_jwks_url:
        key = jwt.PyJWKClient(s.supabase_jwks_url).get_signing_key_from_jwt(token).key
        return jwt.decode(token, key, algorithms=["RS256", "ES256"], audience="authenticated")
    if s.supabase_jwt_secret:
        return jwt.decode(token, s.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
    raise HTTPException(503, "Admin authentication is not configured.")


def require_admin(request: Request, authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token.")
    try:
        claims = _decode(authorization[7:], request.app.state.settings)
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token.")
    if (claims.get("app_metadata") or {}).get("role") != "admin":
        raise HTTPException(403, "Administrator role required.")
    return claims

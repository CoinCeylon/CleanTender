"""Authentication and Access Control.

Supports both:
  1. JWT-compatible Bearer tokens (role-based: buyer, vendor, auditor, admin).
  2. Legacy / Admin X-API-Key header.
"""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import logging
import json
import secrets
from typing import Annotated, Literal

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.user import User

Role = Literal["admin", "buyer", "vendor", "auditor", "anonymous"]

# Never fall back to a secret written in the code: anyone could forge an admin token with it.
JWT_SECRET = settings.jwt_secret or settings.admin_api_key or secrets.token_urlsafe(48)
if not (settings.jwt_secret or settings.admin_api_key):
    logging.getLogger(__name__).warning(
        "JWT_SECRET is not set; using a random key, so logins end when the API restarts"
    )
ALGORITHM = "HS256"
TOKEN_EXPIRY_DAYS = 30
ITERATIONS = 100_000

http_bearer = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------- Password Hashing
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2:sha256:{ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        parts = password_hash.split("$")
        if len(parts) != 3:
            return False
        meta, salt_hex, hash_hex = parts
        _, _, iter_str = meta.split(":")
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected_hash = bytes.fromhex(hash_hex)
        actual_hash = hashlib.pbkdf2_hmac(
            "sha256", plain_password.encode("utf-8"), salt, iterations
        )
        return hmac.compare_digest(actual_hash, expected_hash)
    except Exception:
        return False


# ---------------------------------------------------------------- Token Generation & Verification
def _b64url_encode(data: bytes) -> str:
    return urlsafe_b64encode(data).decode("utf-8").rstrip("=")


def _b64url_decode(s: str) -> bytes:
    padding = 4 - (len(s) % 4)
    if padding and padding != 4:
        s += "=" * padding
    return urlsafe_b64decode(s)


def create_access_token(
    user_id: int, role: str, email: str, expires_delta: timedelta | None = None, *, session_version: int = 0
) -> str:
    now = datetime.now(UTC)
    exp = now + (expires_delta or timedelta(days=TOKEN_EXPIRY_DAYS))
    header = {"alg": ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": str(user_id),
        "profile": settings.profile,
        "email": email,
        "role": role,
        "sv": session_version,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }

    hdr_b64 = _b64url_encode(json.dumps(header).encode("utf-8"))
    pld_b64 = _b64url_encode(json.dumps(payload).encode("utf-8"))
    sig_input = f"{hdr_b64}.{pld_b64}".encode("utf-8")
    sig = hmac.new(JWT_SECRET.encode("utf-8"), sig_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(sig)

    return f"{hdr_b64}.{pld_b64}.{sig_b64}"


def decode_access_token(token: str) -> dict | None:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        hdr_b64, pld_b64, sig_b64 = parts
        sig_input = f"{hdr_b64}.{pld_b64}".encode("utf-8")
        expected_sig = hmac.new(JWT_SECRET.encode("utf-8"), sig_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)

        if not hmac.compare_digest(actual_sig, expected_sig):
            return None

        payload = json.loads(_b64url_decode(pld_b64).decode("utf-8"))
        if payload.get("profile", "legacy") != settings.profile:
            return None
        if "exp" in payload and datetime.now(UTC).timestamp() > payload["exp"]:
            return None
        return payload
    except Exception:
        return None


# ---------------------------------------------------------------- Principal & Dependency Injection
@dataclass(frozen=True)
class Principal:
    role: Role
    user_id: int | None = None
    subject: str | None = None  # Email or wallet address
    user: User | None = None


def get_principal(
    auth_header: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)] = None,
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Principal:
    """Authenticates via Bearer Token or Admin API Key."""
    # 1. Bearer Token check
    if auth_header and auth_header.scheme.lower() == "bearer":
        payload = decode_access_token(auth_header.credentials)
        if payload and "sub" in payload:
            try:
                user_id = int(payload["sub"])
            except (TypeError, ValueError):
                raise AppError(401, "invalid_session", "Sign in again to continue")
            user = db.scalar(select(User).where(User.id == user_id))
            if user:
                if not user.is_active or payload.get("sv", 0) != user.session_version:
                    raise AppError(401, "invalid_session", "Account or session is no longer active. Sign in again.")
                # Disable previously issued demo sessions as well as new logins.
                from app.routers.auth import DEMO_EMAILS
                if user.email in DEMO_EMAILS and not settings.demo_accounts_enabled:
                    raise AppError(401, "demo_disabled", "Demo accounts are disabled. Sign in with another account.")
                return Principal(
                    role=user.role,  # type: ignore[arg-type]
                    user_id=user.id,
                    subject=user.email,
                    user=user,
                )

        raise AppError(401, "invalid_session", "Sign in again to continue")

    # 2. Admin API key check
    expected = settings.admin_api_key
    if x_api_key and expected and hmac.compare_digest(x_api_key.encode(), expected.encode()):
        return Principal(role="admin")

    return Principal(role="anonymous")


def get_current_user(principal: Principal = Depends(get_principal)) -> User:
    if not principal.user:
        raise AppError(401, "unauthorized", "Authentication required")
    return principal.user


def require_roles(*roles: Role):  # noqa: ANN201
    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if principal.role == "anonymous":
            raise AppError(401, "unauthorized", "Authentication required")
        if principal.role not in roles:
            raise AppError(403, "forbidden", f"Role '{principal.role}' is not authorized")
        return principal

    return dependency


def ensure_can_manage(principal: "Principal", creator_id: int | None) -> None:
    """Admins manage every tender; a buyer manages the tenders they created."""
    if principal.role == "admin":
        return
    if principal.role == "buyer" and creator_id == principal.user_id:
        return
    raise AppError(403, "forbidden", "Only the buyer who created this tender (or an admin) can do this")


require_admin = require_roles("admin")
require_buyer = require_roles("buyer", "admin")
require_vendor = require_roles("vendor", "admin")
require_auditor = require_roles("auditor", "admin")


def is_private_tender(tender) -> bool:
    # A cancelled draft never became public. Missing historical publication references
    # are treated conservatively as private rather than leaking unpublished terms.
    return tender.status == 'draft' or (tender.status == 'cancelled' and not (tender.escrow_tx or tender.midnight_contract))


def public_tender_clause():
    from app.models.tender import Tender
    return and_(Tender.status != 'draft', or_(Tender.status != 'cancelled',
        func.coalesce(Tender.escrow_tx, '') != '', func.coalesce(Tender.midnight_contract, '') != ''))


def ensure_can_view(principal: Principal, tender) -> None:
    """Drafts and cancelled unpublished tenders remain private."""
    if is_private_tender(tender):
        ensure_can_manage(principal, tender.creator_id)

"""Argon2id password hashing, opaque token helpers, and EdDSA JWT trust boundary."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

MIN_JWT_ACCESS_TTL_SECONDS = 60
MAX_JWT_ACCESS_TTL_SECONDS = 900

PROD_ARGON2_MEMORY_COST = 65536
PROD_ARGON2_TIME_COST = 3
PROD_ARGON2_PARALLELISM = 2

_PROD_HASHER = PasswordHasher(
    memory_cost=PROD_ARGON2_MEMORY_COST,
    time_cost=PROD_ARGON2_TIME_COST,
    parallelism=PROD_ARGON2_PARALLELISM,
)

# Matches production Argon2id parameters exactly so unknown-email and
# wrong-password paths execute comparable verification cost.
DUMMY_PASSWORD_HASH: str = _PROD_HASHER.hash("dummy-never-matches-constant-path")


class IdentitySecurityError(ValueError):
    """Raised when credentials, passwords, or JWTs fail security checks."""


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    sub: UUID
    sid: UUID
    tid: UUID
    oid: UUID | None
    ver: int
    jti: UUID


def validate_password_policy(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise IdentitySecurityError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise IdentitySecurityError(f"Password must not exceed {MAX_PASSWORD_LENGTH} characters.")


def hash_password(password: str) -> str:
    """Hashes a password strictly using approved production Argon2id parameters."""
    validate_password_policy(password)
    return _PROD_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash or len(password) > MAX_PASSWORD_LENGTH:
        return False
    try:
        return _PROD_HASHER.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError, ValueError, TypeError):
        return False


def dummy_verify_password(password: str) -> None:
    """Runs production-cost Argon2id verify for unknown emails.

    Intentionally returns None so callers cannot accidentally treat its
    return value as an authentication result.
    """
    if len(password) > MAX_PASSWORD_LENGTH:
        return None
    verify_password(DUMMY_PASSWORD_HASH, password)
    return None


def generate_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def hash_opaque_token(raw_token: str) -> bytes:
    if not raw_token:
        raise IdentitySecurityError("Token must be non-empty.")
    return hashlib.sha256(raw_token.encode("utf-8")).digest()


def encode_access_token(
    *,
    private_key: Ed25519PrivateKey,
    key_id: str,
    issuer: str,
    audience: str,
    user_id: UUID,
    session_id: UUID,
    tenant_id: UUID,
    org_id: UUID | None,
    auth_version: int,
    ttl_seconds: int = 600,
) -> str:
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
        raise IdentitySecurityError("ttl_seconds must be an integer (not bool).")
    if not (MIN_JWT_ACCESS_TTL_SECONDS <= ttl_seconds <= MAX_JWT_ACCESS_TTL_SECONDS):
        raise IdentitySecurityError(
            f"ttl_seconds must be between {MIN_JWT_ACCESS_TTL_SECONDS} "
            f"and {MAX_JWT_ACCESS_TTL_SECONDS}."
        )
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "iss": issuer,
        "aud": audience,
        "sub": str(user_id),
        "sid": str(session_id),
        "tid": str(tenant_id),
        "oid": str(org_id) if org_id is not None else None,
        "ver": auth_version,
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, private_key, algorithm="EdDSA", headers={"kid": key_id})


def decode_access_token(
    *,
    token: str,
    public_keys: dict[str, bytes],
    issuer: str,
    audience: str,
) -> AccessTokenClaims:
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "EdDSA":
            raise IdentitySecurityError("Unsupported JWT signing algorithm.")
        kid = header.get("kid")
        if not isinstance(kid, str) or kid not in public_keys:
            raise IdentitySecurityError("Unknown JWT key ID.")
        payload = jwt.decode(
            token,
            public_keys[kid],
            algorithms=["EdDSA"],
            issuer=issuer,
            audience=audience,
            options={
                "require": [
                    "iss",
                    "aud",
                    "sub",
                    "sid",
                    "tid",
                    "ver",
                    "jti",
                    "iat",
                    "nbf",
                    "exp",
                ]
            },
        )
        if "oid" not in payload:
            raise IdentitySecurityError("Missing required oid claim.")
        ver = payload["ver"]
        if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
            raise IdentitySecurityError("Invalid auth version claim.")
        raw_oid = payload.get("oid")
        return AccessTokenClaims(
            sub=UUID(str(payload["sub"])),
            sid=UUID(str(payload["sid"])),
            tid=UUID(str(payload["tid"])),
            oid=UUID(str(raw_oid)) if raw_oid is not None else None,
            ver=ver,
            jti=UUID(str(payload["jti"])),
        )
    except IdentitySecurityError:
        raise
    except Exception as exc:
        raise IdentitySecurityError("Invalid access token.") from exc

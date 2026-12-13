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
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

_DUMMY_HASH = PasswordHasher(memory_cost=8192, time_cost=1, parallelism=1).hash(
    "dummy-never-matches-constant-path"
)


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


def hash_password(
    password: str,
    *,
    memory_cost: int = 65536,
    time_cost: int = 3,
    parallelism: int = 2,
) -> str:
    validate_password_policy(password)
    hasher = PasswordHasher(
        memory_cost=memory_cost,
        time_cost=time_cost,
        parallelism=parallelism,
    )
    return hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    if len(password) > MAX_PASSWORD_LENGTH:
        return False
    hasher = PasswordHasher()
    try:
        return hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def dummy_verify_password(
    password: str,
    *,
    memory_cost: int = 65536,
    time_cost: int = 3,
    parallelism: int = 2,
) -> bool:
    """Executes an Argon2id verify path for unknown emails to curb timing enumeration."""
    hasher = PasswordHasher(
        memory_cost=memory_cost,
        time_cost=time_cost,
        parallelism=parallelism,
    )
    try:
        hasher.verify(_DUMMY_HASH, password[:MAX_PASSWORD_LENGTH])
    except VerifyMismatchError:
        return False
    return False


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
                "require": ["iss", "aud", "sub", "sid", "tid", "ver", "jti", "iat", "nbf", "exp"]
            },
        )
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

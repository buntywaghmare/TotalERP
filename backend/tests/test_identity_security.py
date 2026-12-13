"""TDD tests for identity security primitives & JWT trust boundaries."""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.modules.identity.security import (
    DUMMY_PASSWORD_HASH,
    PROD_ARGON2_MEMORY_COST,
    PROD_ARGON2_PARALLELISM,
    PROD_ARGON2_TIME_COST,
    IdentitySecurityError,
    decode_access_token,
    dummy_verify_password,
    encode_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    validate_password_policy,
    verify_password,
)


def _keypair() -> tuple[Ed25519PrivateKey, bytes]:
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    from cryptography.hazmat.primitives import serialization

    return priv, pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def test_password_policy_bounds() -> None:
    with pytest.raises(IdentitySecurityError, match="12"):
        validate_password_policy("short123!")
    with pytest.raises(IdentitySecurityError, match="128"):
        validate_password_policy("a" * 129)
    validate_password_policy("CorrectHorseBatteryStaple!")


def test_argon2id_hash_verify_and_dummy_params_match_production() -> None:
    pw = "StrongPassphrase!2026"
    pw_hash = hash_password(pw)
    expected_params = (
        f"$argon2id$v=19$m={PROD_ARGON2_MEMORY_COST},"
        f"t={PROD_ARGON2_TIME_COST},p={PROD_ARGON2_PARALLELISM}$"
    )
    assert pw_hash.startswith(expected_params)
    assert verify_password(pw_hash, pw) is True
    assert verify_password(pw_hash, "WrongPassword!2026") is False
    assert DUMMY_PASSWORD_HASH.startswith(expected_params)
    result = dummy_verify_password("WrongPassword!2026")  # type: ignore[func-returns-value]
    assert result is None
    assert not bool(result)


def test_hash_password_rejects_caller_configurable_weak_params() -> None:
    with pytest.raises(TypeError):
        hash_password("StrongPassphrase!2026", memory_cost=8192)  # type: ignore[call-arg]


@pytest.mark.parametrize("bad_hash", ["", "not-a-hash", "$argon2id$v=19$corrupt", "$2b$12$abc"])
def test_malformed_argon2_hash_returns_false_safely(bad_hash: str) -> None:
    assert verify_password(bad_hash, "StrongPassphrase!2026") is False


def test_opaque_token_hash_is_32_bytes_and_not_raw() -> None:
    raw = generate_opaque_token()
    digest = hash_opaque_token(raw)
    assert len(digest) == 32
    assert digest == hash_opaque_token(raw)
    assert raw.encode() != digest


def test_eddsa_jwt_roundtrip() -> None:
    priv, pub_pem = _keypair()
    user_id, session_id, tenant_id, org_id = uuid4(), uuid4(), uuid4(), uuid4()
    token = encode_access_token(
        private_key=priv,
        key_id="k1",
        issuer="https://auth.local",
        audience="global-erp-api",
        user_id=user_id,
        session_id=session_id,
        tenant_id=tenant_id,
        org_id=org_id,
        auth_version=3,
        ttl_seconds=600,
    )
    claims = decode_access_token(
        token=token,
        public_keys={"k1": pub_pem},
        issuer="https://auth.local",
        audience="global-erp-api",
    )
    assert claims.sub == user_id
    assert claims.sid == session_id
    assert claims.tid == tenant_id
    assert claims.oid == org_id
    assert claims.ver == 3


def test_rejects_alg_none_and_hs256_confusion() -> None:
    _, pub_pem = _keypair()
    payload = {
        "iss": "https://auth.local",
        "aud": "global-erp-api",
        "sub": str(uuid4()),
        "sid": str(uuid4()),
        "tid": str(uuid4()),
        "ver": 1,
        "iat": int(datetime.now(UTC).timestamp()),
        "nbf": int(datetime.now(UTC).timestamp()),
        "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
        "jti": str(uuid4()),
    }
    def _b64url(obj: dict[str, object]) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    # Forge an unsigned alg=none JWT directly (wire-format header.payload.)
    # so the negative rejection test never invokes jwt.encode(..., algorithm="none").
    alg_none = f"{_b64url({'alg': 'none', 'typ': 'JWT', 'kid': 'k1'})}.{_b64url(payload)}."
    with pytest.raises(IdentitySecurityError):
        decode_access_token(
            token=alg_none,
            public_keys={"k1": pub_pem},
            issuer="https://auth.local",
            audience="global-erp-api",
        )
    hs256 = jwt.encode(
        payload,
        key="attacker-hs256-symmetric-secret-32b!",
        algorithm="HS256",
        headers={"kid": "k1"},
    )
    with pytest.raises(IdentitySecurityError):
        decode_access_token(
            token=hs256,
            public_keys={"k1": pub_pem},
            issuer="https://auth.local",
            audience="global-erp-api",
        )


def test_rejects_wrong_audience_and_expired_token() -> None:
    priv, pub_pem = _keypair()
    token = encode_access_token(
        private_key=priv,
        key_id="k1",
        issuer="https://auth.local",
        audience="global-erp-api",
        user_id=uuid4(),
        session_id=uuid4(),
        tenant_id=uuid4(),
        org_id=None,
        auth_version=1,
        ttl_seconds=60,
    )
    with pytest.raises(IdentitySecurityError):
        decode_access_token(
            token=token,
            public_keys={"k1": pub_pem},
            issuer="https://auth.local",
            audience="other-api",
        )
    past = datetime.now(UTC) - timedelta(minutes=5)
    expired = jwt.encode(
        {
            "iss": "https://auth.local",
            "aud": "global-erp-api",
            "sub": str(uuid4()),
            "sid": str(uuid4()),
            "tid": str(uuid4()),
            "oid": None,
            "ver": 1,
            "jti": str(uuid4()),
            "iat": int((past - timedelta(minutes=1)).timestamp()),
            "nbf": int((past - timedelta(minutes=1)).timestamp()),
            "exp": int(past.timestamp()),
        },
        priv,
        algorithm="EdDSA",
        headers={"kid": "k1"},
    )
    with pytest.raises(IdentitySecurityError):
        decode_access_token(
            token=expired,
            public_keys={"k1": pub_pem},
            issuer="https://auth.local",
            audience="global-erp-api",
        )


@pytest.mark.parametrize("ttl", [60, 900])
def test_jwt_ttl_boundaries_accepted(ttl: int) -> None:
    priv, pub_pem = _keypair()
    token = encode_access_token(
        private_key=priv,
        key_id="k1",
        issuer="https://auth.local",
        audience="global-erp-api",
        user_id=uuid4(),
        session_id=uuid4(),
        tenant_id=uuid4(),
        org_id=None,
        auth_version=1,
        ttl_seconds=ttl,
    )
    claims = decode_access_token(
        token=token,
        public_keys={"k1": pub_pem},
        issuer="https://auth.local",
        audience="global-erp-api",
    )
    assert claims.oid is None


@pytest.mark.parametrize("bad_ttl", [59, 901, -1, 0, 86400, True, False, "600", 60.5])
def test_jwt_ttl_invalid_values_rejected(bad_ttl: object) -> None:
    priv, _ = _keypair()
    with pytest.raises(IdentitySecurityError, match="ttl_seconds"):
        encode_access_token(
            private_key=priv,
            key_id="k1",
            issuer="https://auth.local",
            audience="global-erp-api",
            user_id=uuid4(),
            session_id=uuid4(),
            tenant_id=uuid4(),
            org_id=None,
            auth_version=1,
            ttl_seconds=bad_ttl,  # type: ignore[arg-type]
        )


def test_jwt_missing_oid_claim_rejected() -> None:
    priv, pub_pem = _keypair()
    now = datetime.now(UTC)
    token_without_oid = jwt.encode(
        {
            "iss": "https://auth.local",
            "aud": "global-erp-api",
            "sub": str(uuid4()),
            "sid": str(uuid4()),
            "tid": str(uuid4()),
            "ver": 1,
            "jti": str(uuid4()),
            "iat": int(now.timestamp()),
            "nbf": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=5)).timestamp()),
        },
        priv,
        algorithm="EdDSA",
        headers={"kid": "k1"},
    )
    with pytest.raises(IdentitySecurityError):
        decode_access_token(
            token=token_without_oid,
            public_keys={"k1": pub_pem},
            issuer="https://auth.local",
            audience="global-erp-api",
        )


def test_jwt_non_null_uuid_oid_accepted() -> None:
    priv, pub_pem = _keypair()
    oid = uuid4()
    token = encode_access_token(
        private_key=priv,
        key_id="k1",
        issuer="https://auth.local",
        audience="global-erp-api",
        user_id=uuid4(),
        session_id=uuid4(),
        tenant_id=uuid4(),
        org_id=oid,
        auth_version=1,
        ttl_seconds=600,
    )
    claims = decode_access_token(
        token=token,
        public_keys={"k1": pub_pem},
        issuer="https://auth.local",
        audience="global-erp-api",
    )
    assert claims.oid == oid

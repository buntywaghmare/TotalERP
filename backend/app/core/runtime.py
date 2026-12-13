"""Environment-driven runtime configuration and Ed25519 key loading for FastAPI."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.config import SecuritySettings


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    security: SecuritySettings
    database_url: str
    jwt_key_id: str
    jwt_private_key: Ed25519PrivateKey
    jwt_public_keys: dict[str, bytes]
    refresh_ttl_days: int = 14


def _load_ed25519_keypair(env: str) -> tuple[str, Ed25519PrivateKey, dict[str, bytes]]:
    key_id = os.environ.get("ERP_JWT_KEY_ID", "local-dev-k1").strip()
    priv_pem = os.environ.get("ERP_JWT_PRIVATE_KEY_PEM", "").strip()
    pub_map_raw = os.environ.get("ERP_JWT_PUBLIC_KEYS_JSON", "").strip()

    if priv_pem:
        priv = serialization.load_pem_private_key(priv_pem.encode("utf-8"), password=None)
        if not isinstance(priv, Ed25519PrivateKey):
            raise RuntimeError("ERP_JWT_PRIVATE_KEY_PEM must be an Ed25519 private key.")
        pub_bytes = priv.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        public_keys: dict[str, bytes] = {key_id: pub_bytes}
        if pub_map_raw:
            parsed = json.loads(pub_map_raw)
            if not isinstance(parsed, dict):
                raise RuntimeError("ERP_JWT_PUBLIC_KEYS_JSON must be a JSON object.")
            for kid, pem in parsed.items():
                public_keys[str(kid)] = str(pem).encode("utf-8")
        return key_id, priv, public_keys

    if env != "local":
        raise RuntimeError("ERP_JWT_PRIVATE_KEY_PEM must be configured outside local env.")

    # Ephemeral dev-only Ed25519 keypair generated in memory for local development.
    ephemeral = Ed25519PrivateKey.generate()
    pub_bytes = ephemeral.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return key_id, ephemeral, {key_id: pub_bytes}


def load_runtime_config() -> RuntimeConfig:
    env = os.environ.get("ERP_ENV", "local").strip().lower()
    db_url = os.environ.get("ERP_APP_DATABASE_URL", "").strip()
    if not db_url:
        raise RuntimeError("ERP_APP_DATABASE_URL environment variable must be set.")

    origins_raw = os.environ.get("ERP_ALLOWED_ORIGINS", "http://localhost:5173").strip()
    allowed_origins = tuple(o.strip() for o in origins_raw.split(",") if o.strip())

    cookie_secure_raw = os.environ.get("ERP_COOKIE_SECURE", "").strip().lower()
    cookie_secure = (env != "local") if not cookie_secure_raw else (cookie_secure_raw == "true")

    issuer = os.environ.get("ERP_JWT_ISSUER", "https://auth.global-erp.local").strip()
    audience = os.environ.get("ERP_JWT_AUDIENCE", "global-erp-api").strip()
    ttl_seconds = int(os.environ.get("ERP_JWT_ACCESS_TTL_SECONDS", "600"))

    security = SecuritySettings(
        env=env,
        allowed_origins=allowed_origins,
        jwt_issuer=issuer,
        jwt_audience=audience,
        cookie_secure=cookie_secure,
        jwt_access_ttl_seconds=ttl_seconds,
    )
    key_id, priv, public_keys = _load_ed25519_keypair(env)
    return RuntimeConfig(
        security=security,
        database_url=db_url,
        jwt_key_id=key_id,
        jwt_private_key=priv,
        jwt_public_keys=public_keys,
    )

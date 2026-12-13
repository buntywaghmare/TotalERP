"""TDD tests for fail-closed application security settings."""

from __future__ import annotations

import pytest

from app.core.config import SecuritySettings


def test_production_requires_secure_cookies() -> None:
    with pytest.raises(ValueError, match="secure cookies"):
        SecuritySettings(
            env="production",
            allowed_origins=("https://erp.example.com",),
            jwt_issuer="https://auth.erp.example.com",
            jwt_audience="global-erp-api",
            cookie_secure=False,
        )


def test_rejects_wildcard_cors_origin() -> None:
    with pytest.raises(ValueError, match="wildcard"):
        SecuritySettings(
            env="local",
            allowed_origins=("*",),
            jwt_issuer="https://auth.local",
            jwt_audience="global-erp-api",
            cookie_secure=False,
        )


def test_rejects_jwt_ttl_over_15_minutes() -> None:
    with pytest.raises(ValueError, match="900"):
        SecuritySettings(
            env="local",
            allowed_origins=("http://localhost:5173",),
            jwt_issuer="https://auth.local",
            jwt_audience="global-erp-api",
            jwt_access_ttl_seconds=901,
            cookie_secure=False,
        )


def test_valid_production_settings_accepted() -> None:
    cfg = SecuritySettings(
        env="production",
        allowed_origins=("https://erp.example.com",),
        jwt_issuer="https://auth.erp.example.com",
        jwt_audience="global-erp-api",
        jwt_access_ttl_seconds=600,
        cookie_secure=True,
    )
    assert cfg.cookie_secure is True
    assert cfg.jwt_access_ttl_seconds == 600

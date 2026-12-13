"""Fail-closed security configuration for Milestone 1."""

from __future__ import annotations

from dataclasses import dataclass

MAX_JWT_ACCESS_TTL_SECONDS = 900


@dataclass(frozen=True, slots=True)
class SecuritySettings:
    env: str
    allowed_origins: tuple[str, ...]
    jwt_issuer: str
    jwt_audience: str
    cookie_secure: bool = True
    jwt_access_ttl_seconds: int = 600
    csrf_cookie_name: str = "csrf_token"
    refresh_cookie_name: str = "refresh_token"
    refresh_cookie_path: str = "/api/v1/auth"

    def __post_init__(self) -> None:
        if self.env != "local" and not self.cookie_secure:
            raise ValueError("Non-local environments require secure cookies (cookie_secure=True).")
        if not self.allowed_origins:
            raise ValueError("allowed_origins must contain at least one explicit origin.")
        if any(origin.strip() == "*" or "*" in origin for origin in self.allowed_origins):
            raise ValueError("allowed_origins must not contain wildcard '*' entries.")
        if not self.jwt_issuer.strip() or not self.jwt_audience.strip():
            raise ValueError("jwt_issuer and jwt_audience must be non-empty.")
        if not (60 <= self.jwt_access_ttl_seconds <= MAX_JWT_ACCESS_TTL_SECONDS):
            raise ValueError(
                f"jwt_access_ttl_seconds must be between 60 and {MAX_JWT_ACCESS_TTL_SECONDS}."
            )

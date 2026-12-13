"""Pure-Python authorization guards mirroring Milestone 1 PostgreSQL contracts."""

from __future__ import annotations

from uuid import UUID

SENSITIVE_PERMISSIONS: frozenset[str] = frozenset(
    {
        "auth:role:create",
        "auth:role:manage",
        "auth:role:assign",
        "auth:membership:invite",
        "auth:membership:manage",
        "audit:log:read",
    }
)


class AuthorizationDeniedError(PermissionError):
    """Raised when an authorization invariant or tenant boundary check fails."""


def validate_tenant_header(*, jwt_tenant_id: UUID, header_tenant_id: str | None) -> None:
    """X-Tenant-ID is never authoritative; if supplied, it must match JWT tid."""
    if header_tenant_id is None:
        return
    try:
        parsed = UUID(header_tenant_id)
    except ValueError as exc:
        raise AuthorizationDeniedError("Header X-Tenant-ID is invalid.") from exc
    if parsed != jwt_tenant_id:
        raise AuthorizationDeniedError("Header X-Tenant-ID mismatch with verified token tenant.")


def check_custom_role_permissions(
    *,
    actor_permissions: set[str] | frozenset[str],
    actor_is_tenant_wide_owner: bool,
    requested_permissions: set[str] | frozenset[str],
) -> None:
    """Prevents privilege escalation when creating/updating custom roles."""
    missing = requested_permissions - actor_permissions
    if missing:
        raise AuthorizationDeniedError(
            f"Actor does not hold requested permission(s): {', '.join(sorted(missing))}"
        )
    sensitive_requested = requested_permissions & SENSITIVE_PERMISSIONS
    if sensitive_requested and not actor_is_tenant_wide_owner:
        raise AuthorizationDeniedError(
            "Sensitive permissions require tenant-wide tenant_owner role: "
            + ", ".join(sorted(sensitive_requested))
        )

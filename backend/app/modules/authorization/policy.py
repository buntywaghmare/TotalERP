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


def check_tenant_mutation_ownership(
    *,
    session_tenant_id: UUID,
    target_tenant_id: UUID,
    actor_permissions: set[str] | frozenset[str],
    required_permission: str,
) -> None:
    """Enforces active-session tenant ownership and actor permission for mutations."""
    if target_tenant_id != session_tenant_id:
        raise AuthorizationDeniedError("Cross-tenant mutation denied.")
    if required_permission not in actor_permissions:
        raise AuthorizationDeniedError(f"Missing required permission: {required_permission}")


def check_role_assignment_or_invite(
    *,
    session_tenant_id: UUID,
    actor_permissions: set[str] | frozenset[str],
    required_permission: str,
    actor_is_tenant_wide_owner: bool,
    target_membership_tenant_id: UUID,
    target_role_tenant_id: UUID | None,
    target_role_permissions: set[str] | frozenset[str],
    target_role_is_tenant_owner: bool,
    target_org_id: UUID | None,
    target_org_tenant_id: UUID | None,
    target_org_active: bool = True,
) -> None:
    """Enforces tenant scope and actual target-role permission checks for assign/invite."""
    check_tenant_mutation_ownership(
        session_tenant_id=session_tenant_id,
        target_tenant_id=target_membership_tenant_id,
        actor_permissions=actor_permissions,
        required_permission=required_permission,
    )
    if target_role_tenant_id is not None and target_role_tenant_id != session_tenant_id:
        raise AuthorizationDeniedError("Target role belongs to another tenant.")
    if target_org_id is not None:
        if target_org_tenant_id != session_tenant_id:
            raise AuthorizationDeniedError("Target organization belongs to another tenant.")
        if not target_org_active:
            raise AuthorizationDeniedError("Target organization is inactive.")
    if target_role_is_tenant_owner:
        if target_org_id is not None:
            raise AuthorizationDeniedError("tenant_owner must be tenant-wide (org_id=None).")
        if not actor_is_tenant_wide_owner:
            raise AuthorizationDeniedError("Only tenant_owner can assign tenant_owner.")
    sensitive_in_role = target_role_permissions & SENSITIVE_PERMISSIONS
    if sensitive_in_role and not actor_is_tenant_wide_owner:
        raise AuthorizationDeniedError(
            "Assigning/inviting a role with sensitive permissions requires tenant_owner: "
            + ", ".join(sorted(sensitive_in_role))
        )

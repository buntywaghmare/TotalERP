"""TDD tests for authorization policy, sensitive perms, and tenant header guard."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.modules.authorization.policy import (
    SENSITIVE_PERMISSIONS,
    AuthorizationDeniedError,
    check_custom_role_permissions,
    validate_tenant_header,
)


def test_tenant_header_mismatch_rejected() -> None:
    t1, t2 = uuid4(), uuid4()
    validate_tenant_header(jwt_tenant_id=t1, header_tenant_id=None)
    validate_tenant_header(jwt_tenant_id=t1, header_tenant_id=str(t1))
    with pytest.raises(AuthorizationDeniedError, match="mismatch"):
        validate_tenant_header(jwt_tenant_id=t1, header_tenant_id=str(t2))
    with pytest.raises(AuthorizationDeniedError, match="invalid"):
        validate_tenant_header(jwt_tenant_id=t1, header_tenant_id="not-a-uuid")


def test_non_owner_cannot_assign_sensitive_permissions() -> None:
    for perm in sorted(SENSITIVE_PERMISSIONS):
        with pytest.raises(AuthorizationDeniedError, match="tenant_owner"):
            check_custom_role_permissions(
                actor_permissions={perm, "auth:role:create"},
                actor_is_tenant_wide_owner=False,
                requested_permissions={perm},
            )


def test_actor_cannot_grant_permission_they_do_not_hold() -> None:
    with pytest.raises(AuthorizationDeniedError, match="does not hold"):
        check_custom_role_permissions(
            actor_permissions={"tenancy:org:read", "auth:role:create"},
            actor_is_tenant_wide_owner=True,
            requested_permissions={"tenancy:org:create"},
        )


def test_tenant_owner_can_assign_held_sensitive_permissions() -> None:
    check_custom_role_permissions(
        actor_permissions={"auth:role:create", "audit:log:read", "tenancy:org:read"},
        actor_is_tenant_wide_owner=True,
        requested_permissions={"audit:log:read", "tenancy:org:read"},
    )

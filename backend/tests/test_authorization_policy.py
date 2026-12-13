"""TDD tests for authorization policy, sensitive perms, and tenant header guard."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.modules.authorization.policy import (
    SENSITIVE_PERMISSIONS,
    AuthorizationDeniedError,
    check_custom_role_permissions,
    check_role_assignment_or_invite,
    check_tenant_mutation_ownership,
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


@pytest.mark.parametrize(
    "perm",
    ["auth:membership:manage", "auth:role:assign"],
)
def test_cross_tenant_mutation_ownership_denied(perm: str) -> None:
    t1, t2 = uuid4(), uuid4()
    with pytest.raises(AuthorizationDeniedError, match="Cross-tenant"):
        check_tenant_mutation_ownership(
            session_tenant_id=t1,
            target_tenant_id=t2,
            actor_permissions={perm},
            required_permission=perm,
        )


@pytest.mark.parametrize("required_perm", ["auth:role:assign", "auth:membership:invite"])
def test_non_owner_cannot_assign_or_invite_sensitive_custom_role(required_perm: str) -> None:
    t1 = uuid4()
    with pytest.raises(AuthorizationDeniedError, match="tenant_owner"):
        check_role_assignment_or_invite(
            session_tenant_id=t1,
            actor_permissions={required_perm},
            required_permission=required_perm,
            actor_is_tenant_wide_owner=False,
            target_membership_tenant_id=t1,
            target_role_tenant_id=t1,
            target_role_permissions={"audit:log:read"},
            target_role_is_tenant_owner=False,
            target_org_id=None,
            target_org_tenant_id=None,
        )


def test_role_assignment_rejects_foreign_role_and_org_and_inactive_org() -> None:
    t1, t2, org_id = uuid4(), uuid4(), uuid4()
    # Foreign role
    with pytest.raises(AuthorizationDeniedError, match="role belongs to another tenant"):
        check_role_assignment_or_invite(
            session_tenant_id=t1,
            actor_permissions={"auth:role:assign"},
            required_permission="auth:role:assign",
            actor_is_tenant_wide_owner=True,
            target_membership_tenant_id=t1,
            target_role_tenant_id=t2,
            target_role_permissions={"tenancy:org:read"},
            target_role_is_tenant_owner=False,
            target_org_id=None,
            target_org_tenant_id=None,
        )
    # Foreign org
    with pytest.raises(AuthorizationDeniedError, match="organization belongs to another tenant"):
        check_role_assignment_or_invite(
            session_tenant_id=t1,
            actor_permissions={"auth:role:assign"},
            required_permission="auth:role:assign",
            actor_is_tenant_wide_owner=True,
            target_membership_tenant_id=t1,
            target_role_tenant_id=None,
            target_role_permissions={"tenancy:org:read"},
            target_role_is_tenant_owner=False,
            target_org_id=org_id,
            target_org_tenant_id=t2,
            target_org_active=True,
        )
    # Inactive org
    with pytest.raises(AuthorizationDeniedError, match="inactive"):
        check_role_assignment_or_invite(
            session_tenant_id=t1,
            actor_permissions={"auth:role:assign"},
            required_permission="auth:role:assign",
            actor_is_tenant_wide_owner=True,
            target_membership_tenant_id=t1,
            target_role_tenant_id=None,
            target_role_permissions={"tenancy:org:read"},
            target_role_is_tenant_owner=False,
            target_org_id=org_id,
            target_org_tenant_id=t1,
            target_org_active=False,
        )
    # Org-scoped tenant_owner
    with pytest.raises(AuthorizationDeniedError, match="tenant-wide"):
        check_role_assignment_or_invite(
            session_tenant_id=t1,
            actor_permissions={"auth:role:assign"},
            required_permission="auth:role:assign",
            actor_is_tenant_wide_owner=True,
            target_membership_tenant_id=t1,
            target_role_tenant_id=None,
            target_role_permissions=set(),
            target_role_is_tenant_owner=True,
            target_org_id=org_id,
            target_org_tenant_id=t1,
            target_org_active=True,
        )

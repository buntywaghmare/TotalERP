"""TDD tests for audit metadata validation & event allowlists."""

from __future__ import annotations

import pytest

from app.modules.audit.validation import (
    AuditValidationError,
    validate_audit_metadata,
    validate_auth_audit_event,
    validate_preauth_audit_event,
)


def test_valid_metadata_passes() -> None:
    result = validate_audit_metadata({"org_code": "HQ", "attempt": 1, "nested": {"reason": "ok"}})
    assert result["org_code"] == "HQ"


@pytest.mark.parametrize(
    "bad_key",
    [
        "password",
        "Password_Hash",
        "refresh_token",
        "invite_token_hash",
        "secret",
        "cookie",
        "Authorization",
        "api_key",
        "private_key",
    ],
)
def test_rejects_forbidden_secret_keys(bad_key: str) -> None:
    with pytest.raises(AuditValidationError, match="forbidden"):
        validate_audit_metadata({"ok": True, bad_key: "value"})


def test_rejects_nested_forbidden_key() -> None:
    with pytest.raises(AuditValidationError, match="forbidden"):
        validate_audit_metadata({"detail": {"token": "abc"}})


def test_rejects_excessive_nesting_depth() -> None:
    with pytest.raises(AuditValidationError, match="depth"):
        validate_audit_metadata({"a": {"b": {"c": "too_deep"}}})


def test_rejects_oversized_metadata() -> None:
    with pytest.raises(AuditValidationError, match="size"):
        validate_audit_metadata({"blob": "x" * 5000})


@pytest.mark.parametrize(
    "forged_event",
    [
        "auth.refresh_reuse_detected",
        "auth.login.succeeded",
        "tenancy.org.created",
        "tenancy.org.updated",
    ],
)
def test_auth_event_allowlist_blocks_internal_and_mutation_forgery(forged_event: str) -> None:
    assert validate_auth_audit_event("auth.access_denied") == "WARN"
    with pytest.raises(AuditValidationError, match="allowlisted"):
        validate_auth_audit_event(forged_event)


def test_preauth_event_allowlist() -> None:
    assert validate_preauth_audit_event("auth.rate_limited") == "WARN"
    with pytest.raises(AuditValidationError, match="allowlisted"):
        validate_preauth_audit_event("auth.login.succeeded")


@pytest.mark.parametrize("bad_num", [float("nan"), float("inf"), float("-inf")])
def test_rejects_nan_and_infinity(bad_num: float) -> None:
    with pytest.raises(AuditValidationError, match="NaN|Infinity"):
        validate_audit_metadata({"metric": bad_num})


def test_rejects_cyclic_dict_and_list() -> None:
    cyclic_dict: dict[str, object] = {}
    cyclic_dict["self"] = cyclic_dict
    with pytest.raises(AuditValidationError, match="cyclic"):
        validate_audit_metadata(cyclic_dict)

    cyclic_list: list[object] = []
    cyclic_list.append(cyclic_list)
    with pytest.raises(AuditValidationError, match="cyclic"):
        validate_audit_metadata({"items": cyclic_list})


def test_rejects_unsupported_json_object_type() -> None:
    with pytest.raises(AuditValidationError, match="Unsupported"):
        validate_audit_metadata({"bad": {1, 2, 3}})

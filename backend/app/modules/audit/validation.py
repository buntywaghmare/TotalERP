"""Strict audit event allowlists and metadata validation."""

from __future__ import annotations

import json
import math
import re
from typing import Any

MAX_METADATA_BYTES = 4096
MAX_METADATA_DEPTH = 2

_FORBIDDEN_KEY_RE = re.compile(
    r"(password|passwd|pwd|token|secret|cookie|authorization|api[_-]?key|private[_-]?key|hash)",
    re.IGNORECASE,
)

# Strictly diagnostic app-callable events only.
# Successful business/auth mutation events (e.g., tenancy.org.created, auth.login.succeeded)
# MUST be written internally via erp_auth.write_internal_audit inside the mutation transaction.
AUTH_AUDIT_EVENT_SEVERITY: dict[str, str] = {
    "auth.access_denied": "WARN",
}

PREAUTH_AUDIT_EVENT_SEVERITY: dict[str, str] = {
    "auth.login.unknown_email": "INFO",
    "auth.invite.invalid_token": "WARN",
    "auth.refresh.invalid_token": "WARN",
    "auth.rate_limited": "WARN",
}


class AuditValidationError(ValueError):
    """Raised when an audit event or metadata payload violates security policy."""


def _check_value(obj: Any, depth: int, active_ids: set[int]) -> None:
    if isinstance(obj, dict):
        obj_id = id(obj)
        if obj_id in active_ids:
            raise AuditValidationError("Audit metadata contains cyclic reference.")
        if depth > MAX_METADATA_DEPTH:
            raise AuditValidationError(
                f"Audit metadata exceeds maximum depth of {MAX_METADATA_DEPTH}."
            )
        active_ids.add(obj_id)
        try:
            for key, val in obj.items():
                if not isinstance(key, str):
                    raise AuditValidationError("Audit metadata keys must be strings.")
                if _FORBIDDEN_KEY_RE.search(key):
                    raise AuditValidationError(f"Audit metadata contains forbidden key: {key}")
                _check_value(val, depth + 1, active_ids)
        finally:
            active_ids.remove(obj_id)
    elif isinstance(obj, list):
        obj_id = id(obj)
        if obj_id in active_ids:
            raise AuditValidationError("Audit metadata contains cyclic reference.")
        if depth > MAX_METADATA_DEPTH:
            raise AuditValidationError(
                f"Audit metadata exceeds maximum depth of {MAX_METADATA_DEPTH}."
            )
        active_ids.add(obj_id)
        try:
            for item in obj:
                _check_value(item, depth + 1, active_ids)
        finally:
            active_ids.remove(obj_id)
    elif isinstance(obj, float):
        if not math.isfinite(obj):
            raise AuditValidationError("Audit metadata must not contain NaN or Infinity.")
    elif obj is not None and not isinstance(obj, (str, int, bool)):
        raise AuditValidationError(f"Unsupported audit metadata value type: {type(obj).__name__}")


def validate_audit_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        raise AuditValidationError("Audit metadata must be a JSON object.")
    _check_value(metadata, depth=1, active_ids=set())
    try:
        encoded = json.dumps(
            metadata,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise AuditValidationError(
            "Audit metadata could not be safely serialized as JSON."
        ) from exc
    if len(encoded) > MAX_METADATA_BYTES:
        raise AuditValidationError(
            f"Audit metadata exceeds maximum size of {MAX_METADATA_BYTES} bytes."
        )
    return metadata


def validate_auth_audit_event(event_type: str) -> str:
    severity = AUTH_AUDIT_EVENT_SEVERITY.get(event_type)
    if severity is None:
        raise AuditValidationError(f"Event type is not allowlisted for auth audit: {event_type}")
    return severity


def validate_preauth_audit_event(event_type: str) -> str:
    severity = PREAUTH_AUDIT_EVENT_SEVERITY.get(event_type)
    if severity is None:
        raise AuditValidationError(
            f"Event type is not allowlisted for pre-auth audit: {event_type}"
        )
    return severity

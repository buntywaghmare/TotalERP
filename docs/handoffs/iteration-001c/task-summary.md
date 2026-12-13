# Iteration 001C — Task Summary

**Branch:** `feat/iter-001c-jwt-security` (from `feat/iter-001b-review-corrections` commit `63a3be8`)  
**Design Revision:** **Rev 6** (now synchronized across `database-design.md`, `acceptance-criteria.md`, `development-status.md`, and `ADR-0001`)  
**Status:** Complete — auto-submitted to existing ChatGPT conversation for independent review.

## Findings Addressed (from `docs/handoffs/iteration-001b/chatgpt-review.md`)
1. **JWT TTL enforcement:** `encode_access_token()` now validates `60 <= ttl_seconds <= 900`, rejects `bool` and non-`int` types, and never silently clamps.
2. **Mandatory `oid` claim:** `decode_access_token()` explicitly checks `if "oid" not in payload: raise IdentitySecurityError(...)` while permitting `oid = None` (`null`) for tenant-wide sessions and validating UUID format when non-null. *(Note: PyJWT's `options["require"]` rejects `null` values, so explicit presence check is used.)*
3. **Regression tests:** Added boundary tests for TTL `60`, `900`, `59`, `901`, `-1`, `0`, `86400`, `True`, `False`, `"600"`, `60.5`; missing `oid` rejected; `oid=None` accepted; valid UUID `oid` accepted.
4. **ADR synchronization:** Updated `ADR-0001` status header from `Rev 5` to `Rev 6`.

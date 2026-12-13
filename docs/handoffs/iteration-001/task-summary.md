# Iteration 001 — Task Summary

**Branch:** `feat/iter-001-security-foundation`  
**Milestone:** Milestone 1 — Multi-Tenant Auth & PostgreSQL 18 RLS Foundation  
**Status:** Complete (awaiting independent review by ChatGPT and Product Owner approval; **not** self-approved).

## Objective
Resolve the 5 remaining Rev 5 security findings in contracts and implement the first TDD pure-Python security foundation slice without installing PostgreSQL 18 or Python 3.14.

## Key Outcomes
1. **Invitation token hash confidentiality:** Updated `database-design.md` so `erp_app` has column-level `SELECT` on `tenant_memberships` **excluding** `invite_token_hash` and `invite_expires_at`.
2. **Sensitive custom-role permission assignment:** Expanded `SENSITIVE_PERMISSIONS` (`auth:role:create`, `auth:role:manage`, `auth:role:assign`, `auth:membership:invite`, `auth:membership:manage`, `audit:log:read`) requiring tenant-wide `tenant_owner` (`organization_id IS NULL`) in both `database-design.md` and `backend/app/modules/authorization/policy.py`.
3. **Cross-tenant mutation protection:** Pure-Python `validate_tenant_header(...)` rejecting mismatched/malformed `X-Tenant-ID`, paired with DB contract checks.
4. **Authentication trust-boundary primitives & tests:** Implemented Argon2id hashing/verification + dummy verify, CSPRNG opaque token + SHA-256 hashing, and `EdDSA`-pinned JWT encode/decode (`alg: none` & `HS256` rejected).
5. **Audit metadata validation:** Implemented strict allowlists (`AUTH_AUDIT_EVENT_SEVERITY`, `PREAUTH_AUDIT_EVENT_SEVERITY`), container depth `<= 2`, serialized size `<= 4096` bytes, and recursive forbidden-secret-key rejection.

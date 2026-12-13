"""Iteration 001D-B3 — AC-19 static enforcement & live FastAPI + RLS integration tests."""

from __future__ import annotations

import hashlib
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.core.config import SecuritySettings
from app.core.db import DatabasePool
from app.core.runtime import RuntimeConfig
from app.main import create_app
from app.modules.identity.security import hash_password

APP_ROOT = Path(__file__).resolve().parent.parent / "app"


def _pg_conn(user: str, pw_env: str) -> psycopg.Connection[tuple[object, ...]]:
    host = os.environ.get("ERP_PG_HOST", "").strip()
    port = os.environ.get("ERP_PG_PORT", "").strip()
    dbname = os.environ.get("ERP_PG_DB", "").strip()
    pw = os.environ.get(pw_env, "")
    if not host or not port or not dbname or not pw:
        pytest.fail(f"Missing required PG env vars for {user} ({pw_env}).")
    return psycopg.connect(host=host, port=int(port), dbname=dbname, user=user, password=pw)


def _app_db_url() -> str:
    host = os.environ.get("ERP_PG_HOST", "").strip()
    port = os.environ.get("ERP_PG_PORT", "").strip()
    dbname = os.environ.get("ERP_PG_DB", "").strip()
    pw = os.environ.get("ERP_PG_APP_PASSWORD", "")
    if not host or not port or not dbname or not pw:
        pytest.fail("Missing ERP_PG_* env vars for erp_app pool.")
    return f"postgresql://erp_app:{pw}@{host}:{port}/{dbname}"


def _make_runtime_config() -> RuntimeConfig:
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return RuntimeConfig(
        security=SecuritySettings(
            env="local",
            allowed_origins=("http://localhost:5173",),
            jwt_issuer="https://auth.global-erp.local",
            jwt_audience="global-erp-api",
            cookie_secure=False,
            jwt_access_ttl_seconds=600,
        ),
        database_url=_app_db_url(),
        jwt_key_id="b3-test-k1",
        jwt_private_key=priv,
        jwt_public_keys={"b3-test-k1": pub_pem},
    )


def _seed_tenant_owner(*, tag: str, password: str, status: str = "active") -> dict[str, str]:
    sfx = f"{tag}-{uuid.uuid4().hex[:8]}"
    slug = f"b3-{sfx}"
    email = f"user-{sfx}@example.com"
    inv_hash = hashlib.sha256(f"inv-{sfx}".encode()).digest()
    expires = datetime.now(UTC) + timedelta(hours=24)
    pw_hash = hash_password(password)

    with _pg_conn("erp_provisioner", "ERP_PG_PROVISIONER_PASSWORD") as prov:
        with prov.cursor() as cur:
            cur.execute(
                "SELECT tenant_id, root_org_id, owner_membership_id "
                "FROM erp_auth.provision_tenant(%s, %s, %s, %s, %s, %s, %s);",
                (
                    slug,
                    f"Tenant {sfx}",
                    f"ROOT-{tag.upper()}",
                    f"Root {tag}",
                    email,
                    inv_hash,
                    expires,
                ),
            )
            row = cur.fetchone()
            assert row is not None
            tenant_id, root_org_id = str(row[0]), str(row[1])
        prov.commit()

    with _pg_conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, %s);",
                (inv_hash, email, pw_hash, f"User {tag.upper()}"),
            )
            u_row = cur.fetchone()
            assert u_row is not None
            user_id = str(u_row[0])
        app.commit()

    if status != "active":
        with _pg_conn("postgres", "ERP_PG_SUPERPASS") as su:
            with su.cursor() as cur:
                cur.execute(
                    "UPDATE public.users SET status = %s WHERE id = %s;",
                    (status, user_id),
                )
            su.commit()

    return {
        "email": email,
        "password": password,
        "user_id": user_id,
        "tenant_id": tenant_id,
        "org_id": root_org_id,
        "org_code": f"ROOT-{tag.upper()}",
    }


# ============================================================================
# AC-19 Static Source Enforcement (runs offline, no PG required)
# ============================================================================


def test_ac19_single_create_session_call_site_is_gated_by_argon2() -> None:
    hits: list[Path] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        if "erp_auth.create_session" in src:
            hits.append(py_file)

    assert len(hits) == 1, f"Expected exactly 1 file referencing create_session, got {hits}"
    target = hits[0]
    assert target.name == "auth_service.py"
    src = target.read_text(encoding="utf-8")

    # Inspect `def login(` body (skipping module docstring).
    login_idx = src.find("def login(")
    assert login_idx != -1, "Missing AuthService.login"
    body = src[login_idx:]
    dummy_idx = body.find("dummy_verify_password(")
    verify_idx = body.find("verify_password(stored_hash, password)")
    create_idx = body.find("FROM erp_auth.create_session(")
    assert dummy_idx != -1, "Missing dummy_verify_password call"
    assert verify_idx != -1, "Missing verify_password(stored_hash, password) call"
    assert create_idx != -1, "Missing erp_auth.create_session call"
    assert dummy_idx < verify_idx < create_idx
    assert src.count("FROM erp_auth.create_session(") == 1


# ============================================================================
# Live FastAPI + Disposable PostgreSQL 18.7 Integration Tests
# ============================================================================


def test_health_ready_and_ac19_login_negative_cases() -> None:
    cfg = _make_runtime_config()
    pool = DatabasePool(cfg.database_url, min_size=1, max_size=2)
    try:
        client = TestClient(create_app(config=cfg, db_pool=pool))
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        # Unknown email -> 401 + preauth audit + 0 sessions.
        r_unk = client.post(
            "/api/v1/auth/login",
            json={
                "email": f"nobody-{uuid.uuid4().hex[:8]}@example.com",
                "password": "ValidPassword123!",
            },
        )
        assert r_unk.status_code == 401

        # Seed active & disabled users.
        active = _seed_tenant_owner(tag="act", password="StrongPassword123!")
        disabled = _seed_tenant_owner(tag="dis", password="StrongPassword123!", status="disabled")

        # Wrong password -> 401 + 0 sessions.
        r_bad_pw = client.post(
            "/api/v1/auth/login",
            json={"email": active["email"], "password": "WrongPassword999!"},
        )
        assert r_bad_pw.status_code == 401

        # Disabled user -> 401 + 0 sessions.
        r_dis = client.post(
            "/api/v1/auth/login",
            json={"email": disabled["email"], "password": disabled["password"]},
        )
        assert r_dis.status_code == 401

        with _pg_conn("postgres", "ERP_PG_SUPERPASS") as su:
            with su.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM public.user_sessions WHERE user_id IN (%s, %s);",
                    (active["user_id"], disabled["user_id"]),
                )
                assert cur.fetchone() == (0,)
    finally:
        pool.close()


def test_full_auth_lifecycle_csrf_rotation_reuse_and_logout() -> None:
    cfg = _make_runtime_config()
    pool = DatabasePool(cfg.database_url, min_size=1, max_size=2)
    try:
        client = TestClient(create_app(config=cfg, db_pool=pool))
        user = _seed_tenant_owner(tag="life", password="StrongPassword123!")

        r_login = client.post(
            "/api/v1/auth/login",
            json={"email": user["email"], "password": user["password"]},
        )
        assert r_login.status_code == 200
        body = r_login.json()
        access = body["access_token"]
        csrf = body["csrf_token"]
        assert body["user"]["tenant_id"] == user["tenant_id"]
        assert "tenant_owner" in body["user"]["roles"]

        # Verify HttpOnly + SameSite=Lax refresh cookie set.
        set_cookie_headers = r_login.headers.get_list("set-cookie")
        rt_header = next(h for h in set_cookie_headers if h.startswith("refresh_token="))
        assert "HttpOnly" in rt_header
        assert "SameSite=lax" in rt_header or "SameSite=Lax" in rt_header
        old_refresh = client.cookies.get("refresh_token")
        assert old_refresh is not None

        # /me works with valid Bearer token, fails with missing/bad token.
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        ).status_code == 401
        r_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
        assert r_me.status_code == 200
        assert r_me.json()["email"] == user["email"]

        # Refresh fails without CSRF header or with disallowed Origin.
        assert client.post("/api/v1/auth/refresh").status_code == 403
        assert client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example"},
        ).status_code == 403

        # Valid refresh rotates refresh token.
        r_ref = client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:5173"},
        )
        assert r_ref.status_code == 200
        new_access = r_ref.json()["access_token"]
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {new_access}"},
        ).status_code == 200

        # Replay OLD refresh token -> 401 and revokes session!
        client.cookies.set("refresh_token", old_refresh, path="/api/v1/auth")
        r_replay = client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:5173"},
        )
        assert r_replay.status_code == 401
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {new_access}"},
        ).status_code == 401

        # Fresh login + logout revokes session (clear replay cookie jar first).
        client.cookies.clear()
        r_login2 = client.post(
            "/api/v1/auth/login",
            json={"email": user["email"], "password": user["password"]},
        )
        assert r_login2.status_code == 200
        access2 = r_login2.json()["access_token"]
        csrf2 = r_login2.json()["csrf_token"]
        r_out = client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf2, "Origin": "http://localhost:5173"},
        )
        assert r_out.status_code == 200
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access2}"},
        ).status_code == 401
    finally:
        pool.close()


def test_rls_pool_reuse_rollback_hygiene_and_concurrent_tenants() -> None:
    cfg = _make_runtime_config()
    # Force a 1-connection pool to prove ZERO cross-tenant GUC leakage across reuse.
    pool = DatabasePool(cfg.database_url, min_size=1, max_size=1)
    try:
        client = TestClient(create_app(config=cfg, db_pool=pool))
        ta = _seed_tenant_owner(tag="pa", password="StrongPassword123!")
        tb = _seed_tenant_owner(tag="pb", password="StrongPassword123!")

        la = client.post(
            "/api/v1/auth/login",
            json={"email": ta["email"], "password": ta["password"]},
        )
        lb = client.post(
            "/api/v1/auth/login",
            json={"email": tb["email"], "password": tb["password"]},
        )
        assert la.status_code == 200 and lb.status_code == 200
        tok_a = la.json()["access_token"]
        tok_b = lb.json()["access_token"]

        # Sequential reuse on the SAME single pooled connection.
        for _ in range(3):
            ra = client.get(
                "/api/v1/auth/rls-context",
                headers={"Authorization": f"Bearer {tok_a}"},
            )
            assert ra.status_code == 200
            assert ra.json()["app_tenant_id"] == ta["tenant_id"]
            assert [o["code"] for o in ra.json()["organizations"]] == [ta["org_code"]]

            rb = client.get(
                "/api/v1/auth/rls-context",
                headers={"Authorization": f"Bearer {tok_b}"},
            )
            assert rb.status_code == 200
            assert rb.json()["app_tenant_id"] == tb["tenant_id"]
            assert [o["code"] for o in rb.json()["organizations"]] == [tb["org_code"]]

        # Rollback hygiene: raised exception inside rls_connection leaves zero stale GUC.
        with pytest.raises(RuntimeError, match="boom"):
            with pool.rls_connection(
                tenant_id=uuid.UUID(ta["tenant_id"]),
                user_id=uuid.UUID(ta["user_id"]),
                org_id=uuid.UUID(ta["org_id"]),
            ):
                raise RuntimeError("boom")

        with pool.app_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_catalog.current_setting('app.tenant_id', true);")
                row = cur.fetchone()
                assert row is None or row[0] in (None, "")

        # Concurrent requests across both tenants on the 1-connection pool.
        def _fetch(tok: str) -> tuple[str, list[str]]:
            r = client.get("/api/v1/auth/rls-context", headers={"Authorization": f"Bearer {tok}"})
            assert r.status_code == 200
            d = r.json()
            return str(d["app_tenant_id"]), [str(o["code"]) for o in d["organizations"]]

        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(_fetch, tok_a if i % 2 == 0 else tok_b) for i in range(8)]
            results = [f.result() for f in futs]

        for i, (tid, codes) in enumerate(results):
            expected = ta if i % 2 == 0 else tb
            assert tid == expected["tenant_id"]
            assert codes == [expected["org_code"]]
    finally:
        pool.close()

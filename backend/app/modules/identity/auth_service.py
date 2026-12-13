"""AC-19 authentication service: Argon2id gate before every `create_session` call.

Trust boundary:
- `erp_auth.create_session` is called ONLY inside `AuthService.login(...)` strictly
  after `verify_password(stored_hash, password)` returns `True`.
- Unknown emails and inactive/locked accounts execute `dummy_verify_password(...)`
  so response timing remains comparable and no session is ever created.
- Refresh tokens are opaque CSPRNG strings; only SHA-256 hashes are sent to PostgreSQL.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.db import DatabasePool
from app.core.runtime import RuntimeConfig
from app.modules.identity.security import (
    AccessTokenClaims,
    dummy_verify_password,
    encode_access_token,
    generate_opaque_token,
    hash_opaque_token,
    verify_password,
)


class AuthenticationError(Exception):
    """Raised when credentials, session, or refresh token validation fails."""


class AuthorizationError(Exception):
    """Raised when an authenticated request fails CSRF or scope checks."""


@dataclass(frozen=True, slots=True)
class AuthenticatedUserContext:
    user_id: UUID
    email: str
    full_name: str
    tenant_id: UUID
    tenant_slug: str
    tenant_name: str
    org_id: UUID | None
    org_code: str | None
    org_name: str | None
    session_id: UUID
    auth_version: int
    roles: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LoginResult:
    access_token: str
    refresh_token: str
    csrf_token: str
    expires_in: int
    user: AuthenticatedUserContext


@dataclass(frozen=True, slots=True)
class RefreshResult:
    access_token: str
    refresh_token: str
    expires_in: int


class AuthService:
    def __init__(self, *, db: DatabasePool, config: RuntimeConfig) -> None:
        self._db = db
        self._config = config

    def login(
        self,
        *,
        email: str,
        password: str,
        client_ip: str | None,
        user_agent: str | None,
        request_id: str | None,
    ) -> LoginResult:
        with self._db.app_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, password_hash, status, failed_login_count, locked_until "
                    "FROM erp_auth.lookup_user_for_login(%s);",
                    (email,),
                )
                user_row = cur.fetchone()

                # Unknown email: dummy Argon2id cost + preauth audit, NO session.
                if user_row is None:
                    dummy_verify_password(password)
                    cur.execute(
                        "SELECT erp_auth.record_preauth_audit("
                        "'auth.login.unknown_email', %s, %s::inet, '{}'::jsonb);",
                        (request_id, client_ip),
                    )
                    conn.commit()
                    raise AuthenticationError("Invalid email or password.")

                user_id = UUID(str(user_row[0]))
                stored_hash = str(user_row[1])
                user_status = str(user_row[2])
                locked_until = user_row[4]

                # Disabled or locked account: dummy Argon2id cost, NO session.
                now = datetime.now(UTC)
                is_locked = isinstance(locked_until, datetime) and locked_until > now
                if user_status != "active" or is_locked:
                    dummy_verify_password(password)
                    raise AuthenticationError("Invalid email or password.")

                # AC-19 mandatory gate: Argon2id password verification MUST succeed.
                password_verified = verify_password(stored_hash, password)
                if not password_verified:
                    cur.execute(
                        "SELECT erp_auth.record_failed_login(%s, %s::inet, %s);",
                        (user_id, client_ip, request_id),
                    )
                    conn.commit()
                    raise AuthenticationError("Invalid email or password.")

                cur.execute(
                    "SELECT tenant_id, tenant_slug, membership_id, auth_version "
                    "FROM erp_auth.list_user_memberships(%s);",
                    (user_id,),
                )
                memberships = cur.fetchall()
                if not memberships:
                    raise AuthenticationError("No active tenant membership found.")

                tenant_id = UUID(str(memberships[0][0]))
                auth_version = int(str(memberships[0][3]))

                raw_refresh = generate_opaque_token()
                refresh_hash = hash_opaque_token(raw_refresh)
                refresh_expires = now + timedelta(days=self._config.refresh_ttl_days)

                # Resolve active root org under transaction-local RLS context before session.
                cur.execute(
                    "SELECT pg_catalog.set_config('app.tenant_id', %s, true), "
                    "pg_catalog.set_config('app.user_id', %s, true);",
                    (str(tenant_id), str(user_id)),
                )
                cur.execute(
                    "SELECT id FROM public.organizations "
                    "WHERE tenant_id = %s AND is_root = true AND status = 'active' LIMIT 1;",
                    (tenant_id,),
                )
                org_row = cur.fetchone()
                org_id: UUID | None = UUID(str(org_row[0])) if org_row else None

                # SINGLE authorized call site to `erp_auth.create_session` (AC-19).
                cur.execute(
                    "SELECT session_id, family_id "
                    "FROM erp_auth.create_session(%s, %s, %s, %s, %s, %s::inet, %s);",
                    (
                        user_id,
                        tenant_id,
                        org_id,
                        refresh_hash,
                        refresh_expires,
                        client_ip,
                        user_agent,
                    ),
                )
                sess_row = cur.fetchone()
                if sess_row is None:
                    raise AuthenticationError("Unable to create session.")
                session_id = UUID(str(sess_row[0]))
            conn.commit()

        claims = AccessTokenClaims(
            sub=user_id,
            sid=session_id,
            tid=tenant_id,
            oid=org_id,
            ver=auth_version,
            jti=session_id,
        )
        user_ctx = self.verify_session_and_load_me(claims)
        access_token = encode_access_token(
            private_key=self._config.jwt_private_key,
            key_id=self._config.jwt_key_id,
            issuer=self._config.security.jwt_issuer,
            audience=self._config.security.jwt_audience,
            user_id=user_id,
            session_id=session_id,
            tenant_id=tenant_id,
            org_id=org_id,
            auth_version=auth_version,
            ttl_seconds=self._config.security.jwt_access_ttl_seconds,
        )
        csrf_token = generate_opaque_token()
        return LoginResult(
            access_token=access_token,
            refresh_token=raw_refresh,
            csrf_token=csrf_token,
            expires_in=self._config.security.jwt_access_ttl_seconds,
            user=user_ctx,
        )

    def refresh(
        self,
        *,
        raw_refresh_token: str,
        client_ip: str | None,
        request_id: str | None,
    ) -> RefreshResult:
        token_hash = hash_opaque_token(raw_refresh_token)
        new_raw = generate_opaque_token()
        new_hash = hash_opaque_token(new_raw)
        new_expires = datetime.now(UTC) + timedelta(days=self._config.refresh_ttl_days)

        with self._db.app_connection() as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute(
                        "SELECT session_id, user_id, tenant_id, org_id, auth_version, reused "
                        "FROM erp_auth.rotate_refresh_token(%s, %s, %s, %s::inet, %s);",
                        (token_hash, new_hash, new_expires, client_ip, request_id),
                    )
                    row = cur.fetchone()
                except Exception as exc:
                    conn.rollback()
                    raise AuthenticationError("Invalid or expired refresh token.") from exc
                conn.commit()

        if row is None:
            raise AuthenticationError("Invalid or expired refresh token.")

        session_id = UUID(str(row[0]))
        user_id = UUID(str(row[1]))
        tenant_id = UUID(str(row[2]))
        org_id = UUID(str(row[3])) if row[3] is not None else None
        auth_version = int(str(row[4]))
        reused = bool(row[5])

        if reused:
            raise AuthenticationError("Refresh token reuse detected; session revoked.")

        access_token = encode_access_token(
            private_key=self._config.jwt_private_key,
            key_id=self._config.jwt_key_id,
            issuer=self._config.security.jwt_issuer,
            audience=self._config.security.jwt_audience,
            user_id=user_id,
            session_id=session_id,
            tenant_id=tenant_id,
            org_id=org_id,
            auth_version=auth_version,
            ttl_seconds=self._config.security.jwt_access_ttl_seconds,
        )
        return RefreshResult(
            access_token=access_token,
            refresh_token=new_raw,
            expires_in=self._config.security.jwt_access_ttl_seconds,
        )

    def logout(self, *, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token:
            return
        token_hash = hash_opaque_token(raw_refresh_token)
        with self._db.app_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT erp_auth.revoke_session_by_refresh(%s, 'user_logout');",
                    (token_hash,),
                )
            conn.commit()

    def verify_session_and_load_me(self, claims: AccessTokenClaims) -> AuthenticatedUserContext:
        """Bind JWT `sub/sid/tid/oid/ver` strictly against live RLS-scoped DB rows."""
        with self._db.rls_connection(
            tenant_id=claims.tid,
            user_id=claims.sub,
            org_id=claims.oid,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT s.user_id, s.active_tenant_id, s.active_org_id, "
                    "s.revoked_at, s.expires_at "
                    "FROM public.user_sessions s WHERE s.id = %s;",
                    (claims.sid,),
                )
                s_row = cur.fetchone()
                if s_row is None:
                    raise AuthenticationError("Session not found.")
                s_uid = UUID(str(s_row[0]))
                s_tid = UUID(str(s_row[1]))
                s_oid = UUID(str(s_row[2])) if s_row[2] is not None else None
                revoked_at = s_row[3]
                expires_at = s_row[4]
                if revoked_at is not None or (
                    isinstance(expires_at, datetime) and expires_at <= datetime.now(UTC)
                ):
                    raise AuthenticationError("Session revoked or expired.")
                if s_uid != claims.sub or s_tid != claims.tid or s_oid != claims.oid:
                    raise AuthenticationError("Session context mismatch.")

                cur.execute(
                    "SELECT tm.id, tm.status, tm.auth_version, t.slug, t.name "
                    "FROM public.tenant_memberships tm "
                    "JOIN public.tenants t ON t.id = tm.tenant_id "
                    "WHERE tm.tenant_id = %s AND tm.user_id = %s;",
                    (claims.tid, claims.sub),
                )
                m_row = cur.fetchone()
                if m_row is None:
                    raise AuthenticationError("Membership not found.")
                mem_id = UUID(str(m_row[0]))
                mem_status = str(m_row[1])
                db_auth_ver = int(str(m_row[2]))
                tenant_slug = str(m_row[3])
                tenant_name = str(m_row[4])
                if mem_status != "active" or db_auth_ver != claims.ver:
                    raise AuthenticationError("Membership inactive or token revoked.")

                cur.execute(
                    "SELECT u.email, u.full_name, u.status FROM public.users u WHERE u.id = %s;",
                    (claims.sub,),
                )
                u_row = cur.fetchone()
                if u_row is None or str(u_row[2]) != "active":
                    raise AuthenticationError("User inactive or missing.")
                email = str(u_row[0])
                full_name = str(u_row[1])

                org_code: str | None = None
                org_name: str | None = None
                if claims.oid is not None:
                    cur.execute(
                        "SELECT o.code, o.name FROM public.organizations o "
                        "WHERE o.id = %s AND o.tenant_id = %s;",
                        (claims.oid, claims.tid),
                    )
                    o_row = cur.fetchone()
                    if o_row is not None:
                        org_code = str(o_row[0])
                        org_name = str(o_row[1])

                cur.execute(
                    "SELECT DISTINCT r.code FROM public.membership_roles mr "
                    "JOIN public.roles r ON r.id = mr.role_id "
                    "WHERE mr.membership_id = %s AND mr.tenant_id = %s "
                    "ORDER BY r.code;",
                    (mem_id, claims.tid),
                )
                roles = tuple(str(r[0]) for r in cur.fetchall())

        return AuthenticatedUserContext(
            user_id=claims.sub,
            email=email,
            full_name=full_name,
            tenant_id=claims.tid,
            tenant_slug=tenant_slug,
            tenant_name=tenant_name,
            org_id=claims.oid,
            org_code=org_code,
            org_name=org_name,
            session_id=claims.sid,
            auth_version=db_auth_ver,
            roles=roles,
        )

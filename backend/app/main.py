"""FastAPI application for Global ERP SaaS — Milestone 1 (001D-B3)."""

import hmac
import ipaddress
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.db import DatabasePool
from app.core.runtime import RuntimeConfig, load_runtime_config
from app.modules.identity.auth_service import (
    AuthenticatedUserContext,
    AuthenticationError,
    AuthService,
)
from app.modules.identity.security import IdentitySecurityError, decode_access_token

logger = logging.getLogger("global_erp.auth")


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class UserContextResponse(BaseModel):
    user_id: str
    email: str
    full_name: str
    tenant_id: str
    tenant_slug: str
    tenant_name: str
    org_id: str | None
    org_code: str | None
    org_name: str | None
    session_id: str
    auth_version: int
    roles: list[str]


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    csrf_token: str
    user: UserContextResponse


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int


def _to_user_response(ctx: AuthenticatedUserContext) -> UserContextResponse:
    return UserContextResponse(
        user_id=str(ctx.user_id),
        email=ctx.email,
        full_name=ctx.full_name,
        tenant_id=str(ctx.tenant_id),
        tenant_slug=ctx.tenant_slug,
        tenant_name=ctx.tenant_name,
        org_id=str(ctx.org_id) if ctx.org_id is not None else None,
        org_code=ctx.org_code,
        org_name=ctx.org_name,
        session_id=str(ctx.session_id),
        auth_version=ctx.auth_version,
        roles=list(ctx.roles),
    )


def _safe_inet(request: Request) -> str | None:
    if not request.client or not request.client.host:
        return None
    try:
        return str(ipaddress.ip_address(request.client.host))
    except ValueError:
        return None


def _check_csrf(request: Request, config: RuntimeConfig) -> None:
    """Enforce double-submit CSRF cookie/header + explicit Origin check."""
    sec = config.security
    origin = request.headers.get("origin", "").strip()
    if origin and origin not in sec.allowed_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed.")
    csrf_cookie = request.cookies.get(sec.csrf_cookie_name, "")
    csrf_header = request.headers.get("x-csrf-token", "")
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF check failed.")


def create_app(
    *,
    config: RuntimeConfig | None = None,
    db_pool: DatabasePool | None = None,
) -> FastAPI:
    runtime = config or load_runtime_config()
    pool = db_pool or DatabasePool(runtime.database_url)
    owns_pool = db_pool is None
    auth_service = AuthService(db=pool, config=runtime)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if owns_pool:
                pool.close()

    app = FastAPI(
        title="Global ERP SaaS API",
        version="0.1.0",
        description="Multi-tenant ERP authentication & PostgreSQL 18 RLS foundation (001D-B3).",
        lifespan=lifespan,
    )
    app.state.runtime = runtime
    app.state.db = pool
    app.state.auth = auth_service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(runtime.security.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    @app.exception_handler(AuthenticationError)
    async def _auth_error_handler(_: Request, exc: AuthenticationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": str(exc)},
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(IdentitySecurityError)
    async def _id_error_handler(_: Request, exc: IdentitySecurityError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": str(exc)},
            headers={"WWW-Authenticate": "Bearer"},
        )

    def get_current_user(request: Request) -> AuthenticatedUserContext:
        authorization = request.headers.get("authorization", "")
        if not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Bearer access token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = authorization.removeprefix("Bearer ").strip()
        claims = decode_access_token(
            token=token,
            public_keys=runtime.jwt_public_keys,
            issuer=runtime.security.jwt_issuer,
            audience=runtime.security.jwt_audience,
        )
        return auth_service.verify_session_and_load_me(claims)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "global-erp-saas-api"}

    @app.get("/ready", tags=["system"])
    def ready() -> dict[str, str]:
        if not pool.ping():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable.",
            )
        return {"status": "ready", "database": "ok"}

    @app.post("/api/v1/auth/login", response_model=LoginResponse, tags=["auth"])
    def login(body: LoginRequest, request: Request, response: Response) -> LoginResponse:
        req_id = request.headers.get("x-request-id") or str(uuid4())
        client_ip = _safe_inet(request)
        user_agent = request.headers.get("user-agent")
        result = auth_service.login(
            email=body.email,
            password=body.password,
            client_ip=client_ip,
            user_agent=user_agent,
            request_id=req_id,
        )
        sec = runtime.security
        response.set_cookie(
            key=sec.refresh_cookie_name,
            value=result.refresh_token,
            httponly=True,
            secure=sec.cookie_secure,
            samesite="lax",
            path=sec.refresh_cookie_path,
            max_age=runtime.refresh_ttl_days * 86400,
        )
        response.set_cookie(
            key=sec.csrf_cookie_name,
            value=result.csrf_token,
            httponly=False,
            secure=sec.cookie_secure,
            samesite="lax",
            path="/",
            max_age=runtime.refresh_ttl_days * 86400,
        )
        logger.info(
            "auth.login.succeeded tenant_id=%s request_id=%s",
            result.user.tenant_id,
            req_id,
        )
        return LoginResponse(
            access_token=result.access_token,
            expires_in=result.expires_in,
            csrf_token=result.csrf_token,
            user=_to_user_response(result.user),
        )

    @app.post("/api/v1/auth/refresh", response_model=RefreshResponse, tags=["auth"])
    def refresh(request: Request, response: Response) -> RefreshResponse:
        _check_csrf(request, runtime)
        sec = runtime.security
        raw_refresh = request.cookies.get(sec.refresh_cookie_name, "")
        if not raw_refresh:
            raise AuthenticationError("Missing refresh token cookie.")
        req_id = request.headers.get("x-request-id") or str(uuid4())
        client_ip = _safe_inet(request)
        result = auth_service.refresh(
            raw_refresh_token=raw_refresh,
            client_ip=client_ip,
            request_id=req_id,
        )
        response.set_cookie(
            key=sec.refresh_cookie_name,
            value=result.refresh_token,
            httponly=True,
            secure=sec.cookie_secure,
            samesite="lax",
            path=sec.refresh_cookie_path,
            max_age=runtime.refresh_ttl_days * 86400,
        )
        return RefreshResponse(
            access_token=result.access_token,
            expires_in=result.expires_in,
        )

    @app.post("/api/v1/auth/logout", tags=["auth"])
    def logout(request: Request, response: Response) -> dict[str, str]:
        _check_csrf(request, runtime)
        sec = runtime.security
        auth_service.logout(raw_refresh_token=request.cookies.get(sec.refresh_cookie_name))
        response.delete_cookie(key=sec.refresh_cookie_name, path=sec.refresh_cookie_path)
        response.delete_cookie(key=sec.csrf_cookie_name, path="/")
        return {"status": "logged_out"}

    @app.get("/api/v1/auth/me", response_model=UserContextResponse, tags=["auth"])
    def me(
        current_user: Annotated[AuthenticatedUserContext, Depends(get_current_user)],
    ) -> UserContextResponse:
        return _to_user_response(current_user)

    @app.get("/api/v1/auth/rls-context", tags=["auth"])
    def rls_context(
        current_user: Annotated[AuthenticatedUserContext, Depends(get_current_user)],
    ) -> dict[str, object]:
        """Returns tenant-scoped organizations strictly under `SET LOCAL` RLS."""
        with pool.rls_connection(
            tenant_id=current_user.tenant_id,
            user_id=current_user.user_id,
            org_id=current_user.org_id,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT pg_catalog.current_setting('app.tenant_id', true), "
                    "pg_catalog.current_setting('app.user_id', true);"
                )
                guc_row = cur.fetchone()
                cur.execute(
                    "SELECT id, code, name, is_root FROM public.organizations ORDER BY code;"
                )
                orgs = [
                    {
                        "id": str(r[0]),
                        "code": str(r[1]),
                        "name": str(r[2]),
                        "is_root": bool(r[3]),
                    }
                    for r in cur.fetchall()
                ]
        return {
            "app_tenant_id": str(guc_row[0]) if guc_row else None,
            "app_user_id": str(guc_row[1]) if guc_row else None,
            "organizations": orgs,
        }

    return app


def get_asgi_app() -> FastAPI:
    """Lazy ASGI factory for `uvicorn --factory app.main:get_asgi_app`."""
    return create_app()

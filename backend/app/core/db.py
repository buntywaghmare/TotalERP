"""PostgreSQL connection pool with strict transaction-local RLS context."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool


class DatabasePool:
    """Thread-safe pool connecting strictly as the low-privilege `erp_app` role."""

    def __init__(self, conninfo: str, *, min_size: int = 1, max_size: int = 10) -> None:
        self._pool: ConnectionPool[psycopg.Connection[tuple[object, ...]]] = ConnectionPool(
            conninfo=conninfo,
            min_size=min_size,
            max_size=max_size,
            open=True,
        )

    def close(self) -> None:
        self._pool.close()

    def ping(self) -> bool:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                row = cur.fetchone()
                return row == (1,)

    @contextmanager
    def app_connection(self) -> Iterator[psycopg.Connection[tuple[object, ...]]]:
        """Yield a pooled `erp_app` connection with guaranteed rollback on error."""
        with self._pool.connection() as conn:
            try:
                yield conn
            except Exception:
                conn.rollback()
                raise

    @contextmanager
    def rls_connection(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        org_id: UUID | None,
    ) -> Iterator[psycopg.Connection[tuple[object, ...]]]:
        """Yield a pooled `erp_app` connection with strictly transaction-local GUCs.

        Uses parameterized `pg_catalog.set_config(..., true)` (identical to `SET LOCAL`)
        so PostgreSQL automatically clears all context on commit OR rollback, preventing
        cross-tenant leakage across pooled connection reuse.
        """
        with self._pool.connection() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT "
                        "pg_catalog.set_config('app.tenant_id', %s, true), "
                        "pg_catalog.set_config('app.user_id', %s, true), "
                        "pg_catalog.set_config('app.org_id', %s, true);",
                        (str(tenant_id), str(user_id), str(org_id) if org_id is not None else ""),
                    )
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

"""
FastAPI dependencies for database and utilities.
Provides database connection wrapper and helper functions.
"""

import asyncio
from typing import Generator, Dict, Any, List, Optional
from fastapi import Depends
from psycopg2.extras import RealDictCursor
from db.postgresql import postgresql_queries
from core.config import settings


class DatabaseWrapper:
    """
    Database wrapper using the shared connection pool.
    Sync methods are kept for backward compatibility.
    Async methods (prefixed with a_) run in a thread pool so the event loop is not blocked.
    """

    def _fetch_one_sync(self, query: str, params):
        with postgresql_queries.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query, params or {})
                row = cursor.fetchone()
                conn.commit()
                return dict(row) if row else None

    def _fetch_all_sync(self, query: str, params):
        with postgresql_queries.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query, params or {})
                rows = cursor.fetchall()
                conn.commit()
                return [dict(row) for row in rows]

    def _execute_sync(self, query: str, params):
        with postgresql_queries.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params or {})
                conn.commit()

    # --- Sync methods (backward compatible) ---

    def fetch_one(self, query: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        return self._fetch_one_sync(query, params)

    def fetch_all(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        return self._fetch_all_sync(query, params)

    def execute(self, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        return self._execute_sync(query, params)

    # --- Async methods (non-blocking, for use in async route handlers) ---

    async def a_fetch_one(self, query: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._fetch_one_sync, query, params)

    async def a_fetch_all(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._fetch_all_sync, query, params)

    async def a_execute(self, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._execute_sync, query, params)


def get_db() -> Generator[DatabaseWrapper, None, None]:
    """FastAPI dependency for database wrapper."""
    db = DatabaseWrapper()
    try:
        yield db
    finally:
        pass


def base_url() -> str:
    """Get base URL for email links."""
    raw = settings.FRONTEND_URLS[0] if settings.FRONTEND_URLS else "http://127.0.0.1:8002"
    return raw.strip().rstrip("/")

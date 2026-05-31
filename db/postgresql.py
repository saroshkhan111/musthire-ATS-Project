import asyncio
import functools
import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool, PoolError
from typing import Optional
from contextlib import contextmanager
import logging

logger = logging.getLogger(__name__)

from core.config import settings

DB_USER = settings.DB_USER
DB_PASSWORD = settings.DB_PASSWORD
DB_HOST = settings.DB_HOST
DB_PORT = settings.DB_PORT
DB_NAME = settings.DB_NAME


class PostgreSQLQueries:
    """
    PostgreSQL database query handler using a ThreadedConnectionPool.
    The pool is initialized once at app startup and shared across all requests.
    """

    def __init__(self):
        self.db_params = {
            "dbname": DB_NAME,
            "user": DB_USER,
            "password": DB_PASSWORD,
            "host": DB_HOST,
            "port": DB_PORT,
            "options": "-c timezone=UTC",
        }
        self._pool: Optional[ThreadedConnectionPool] = None

    def init_pool(self, minconn: int = 2, maxconn: int = 20):
        """Initialize the connection pool. Must be called once at app startup."""
        if self._pool is None:
            self._pool = ThreadedConnectionPool(minconn, maxconn, **self.db_params)
            logger.info(f"DB connection pool initialized — min={minconn}, max={maxconn}")

    def close_pool(self):
        """Close all connections in the pool. Must be called at app shutdown."""
        if self._pool:
            self._pool.closeall()
            self._pool = None
            logger.info("DB connection pool closed.")

    @contextmanager
    def get_connection(self):
        """Borrow a connection from the pool and return it when done."""
        if self._pool is None:
            raise RuntimeError("Connection pool is not initialized. Call init_pool() at startup.")

        conn = None
        try:
            conn = self._pool.getconn()
            yield conn
        except PoolError:
            logger.error("Connection pool exhausted — no available connections.")
            raise
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            if conn:
                self._pool.putconn(conn)


# Shared instance — pool is initialized later via init_pool() at app startup
postgresql_queries = PostgreSQLQueries()


async def async_execute_db_action(query, params=None, fetchone=False, fetchall=False, commit=False, result_handler=None, logger=None, ServiceResult=None):
    """
    Non-blocking version of execute_db_action for use inside async FastAPI handlers.
    Runs the synchronous DB call in a thread pool so the event loop is never blocked.
    """
    loop = asyncio.get_event_loop()
    func = functools.partial(
        execute_db_action,
        query,
        params=params,
        fetchone=fetchone,
        fetchall=fetchall,
        commit=commit,
        result_handler=result_handler,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    return await loop.run_in_executor(None, func)


def execute_db_action(query, params=None, fetchone=False, fetchall=False, commit=False, result_handler=None, logger=None, ServiceResult=None):
    if ServiceResult is None:
        raise TypeError("ServiceResult is required for execute_db_action")
    try:
        with postgresql_queries.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params or ())
                if commit:
                    conn.commit()
                if result_handler is not None:
                    return ServiceResult(success=True, message="Success", data=result_handler(cursor))
                if fetchone:
                    row = cursor.fetchone()
                    if row and cursor.description:
                        columns = [desc[0] for desc in cursor.description]
                        data = dict(zip(columns, row))
                        return ServiceResult(success=True, message="Success", data=data if data else "")
                    return ServiceResult(success=True, message="Success", data=None)
                if fetchall:
                    rows = cursor.fetchall()
                    if rows and cursor.description:
                        columns = [desc[0] for desc in cursor.description]
                        data = [dict(zip(columns, row)) for row in rows]
                        return ServiceResult(success=True, message="Success", data=data)
                    return ServiceResult(success=True, message="Success", data=[])
                return ServiceResult(success=True, message="Success")
    except PoolError:
        if logger:
            logger.error("DB pool exhausted — request rejected.")
        return ServiceResult(success=False, message="Service temporarily unavailable. Please try again shortly.", data=None, status_code=503)
    except Exception as e:
        if logger:
            logger.error(f"Database error: {e}")
        return ServiceResult(success=False, message=str(e), data=None, status_code=500)


# ============================================
# RECRUITMENT ANALYTICS FUNCTIONS
# ============================================

def get_recruitment_analytics_data():
    """
    Fetch recruitment analytics data for HR dashboard.
    Retrieves job analytics directly from the database view for efficiency.

    Returns:
        list: List of job analytics dictionaries.
    """
    query = """
        SELECT 
            job_id,
            role,
            requisition_request_date,
            date_filled,
            time_to_fill_days,
            total_offer_made,
            total_hired,
            offer_accepted,
            offer_rejected,
            tags
        FROM recruitment_analytics
        ORDER BY requisition_request_date DESC;
    """
    
    try:
        with postgresql_queries.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query)
                results = cursor.fetchall()
                
                # RealDictCursor automatically dict banata hai
                # Lekin conversion ensure karne ke liye
                data = [dict(row) for row in results]
                
                logger.info(f"Fetched {len(data)} recruitment analytics records")
                return data
                
    except Exception as e:
        logger.error(f"Error fetching recruitment analytics: {e}")
        raise


async def async_get_recruitment_analytics_data():
    """Non-blocking version of get_recruitment_analytics_data for async FastAPI handlers."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, get_recruitment_analytics_data)

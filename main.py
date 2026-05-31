
import logging
import uvicorn
import sys
import os

# Add the api directory to path for proper imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.config import settings
from core.logging_config import configure_logging

configure_logging(settings)

log = logging.getLogger(__name__)


def check_and_setup_database():
    """
    Entry point for database setup.

    - If settings.RUN_MIGRATIONS is False, skip running migrations.
    - If True, run migrations unless MIGRATION_SKIP_WHEN_UP_TO_DATE is true and the DB
      already has all steps logged as successful with Hold (mh_status id=18) present.
    """
    log.info(
        "Migration settings: RUN_MIGRATIONS=%s MIGRATION_SKIP_WHEN_UP_TO_DATE=%s "
        "MIGRATION_RUN_SHARE_RESUME_BACKFILL=%s LOCAL=%s",
        settings.RUN_MIGRATIONS,
        settings.MIGRATION_SKIP_WHEN_UP_TO_DATE,
        settings.MIGRATION_RUN_SHARE_RESUME_BACKFILL,
        settings.LOCAL,
    )
    if not settings.RUN_MIGRATIONS:
        log.info("Database migration skipped (RUN_MIGRATIONS=false)")
        return True

    log.info("Running database migration on startup")
    return run_migration()


def run_migration():
    """Run the database migration script."""
    try:
        from db.migrations.migrate_modern_hire_schema import run_migration as migrate
        success = migrate()
        if success:
            log.info("Database migration completed successfully")
        return success
    except Exception:
        log.error("Database migration failed", exc_info=True)
        return False


def lambda_handler(event, context):
    """AWS Lambda handler."""
    from mangum import Mangum
    from api import app
    mangum_handler = Mangum(app)
    return mangum_handler(event, context)


if __name__ == "__main__":
    # Migrations run in FastAPI lifespan (api.api); avoid running them twice here and on import.
    log.info("Starting FastAPI (port=%s, docs at /docs)", settings.APP_PORT)
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=settings.APP_PORT,
        log_level="info",
        reload=False,
    )

#!/usr/bin/env python3
"""
Migration Script: Update "Application Received" to "Applied" status

This script updates the status name in mh_status table from 
"Application Received" to "Applied" for status_id = 1.

Run this ONCE on existing databases to apply the change.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import psycopg2
from core.config import settings
from dependencies.logger import Logger

logger = Logger(name="AppliedStatusMigration", level="INFO")


def get_db_connection():
    """Connect to target database."""
    return psycopg2.connect(
        dbname=settings.DB_NAME,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        host=settings.DB_HOST,
        port=settings.DB_PORT
    )


def migrate_applied_status():
    """Update 'Application Received' to 'Applied' in mh_status table."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check current status
        cursor.execute("SELECT id, status FROM mh_status WHERE id = 1")
        result = cursor.fetchone()
        
        if result:
            current_status = result[1]
            logger.info(f"Current status for id=1: '{current_status}'")
            
            if current_status == "Applied":
                logger.info("Status already set to 'Applied'. No migration needed.")
            else:
                # Update to "Applied"
                cursor.execute("""
                    UPDATE mh_status 
                    SET status = 'Applied', 
                        description = 'The candidate has applied for the job'
                    WHERE id = 1
                """)
                conn.commit()
                logger.info("Successfully updated status from 'Application Received' to 'Applied'")
        else:
            # Insert if not exists
            cursor.execute("""
                INSERT INTO mh_status (id, status, description) 
                VALUES (1, 'Applied', 'The candidate has applied for the job')
                ON CONFLICT (id) DO UPDATE SET 
                    status = 'Applied',
                    description = 'The candidate has applied for the job'
            """)
            conn.commit()
            logger.info("Inserted 'Applied' status with id=1")
        
        cursor.close()
        conn.close()
        return True
        
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        return False


if __name__ == "__main__":
    logger.info("=" * 50)
    logger.info("Applied Status Migration")
    logger.info("=" * 50)
    
    success = migrate_applied_status()
    
    if success:
        logger.info("Migration completed successfully!")
    else:
        logger.error("Migration failed!")
    
    sys.exit(0 if success else 1)

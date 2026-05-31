from db.postgresql import execute_db_action
from modules.auth.models import create_user_table
from modules.jobs.models import CREATE_JOBS_TABLE
from modules.candidate.models import CREATE_CANDIDATE_TABLE
from modules.applications.models import CREATE_APPLICATION_TABLE
from dependencies.logger import logger
from core.schemas import ServiceResult
from dependencies.logger import Logger

logger = Logger(name="CreateTables", level="INFO")

def create_tables():
    result = execute_db_action(
        create_user_table,
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult
    )
    if result.success:
        logger.info("User table created successfully")
    else:
        logger.error(f"Failed to create user table: {result.message}")

    result = execute_db_action(
        CREATE_JOBS_TABLE,
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult
    )
    if result.success:
        logger.info("Jobs table created successfully")
    else:
        logger.error(f"Failed to create jobs table: {result.message}")

    result = execute_db_action(
        CREATE_CANDIDATE_TABLE,
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult
    )
    if result.success:
        logger.info("Candidates table created successfully")
    else:
        logger.error(f"Failed to create candidates table: {result.message}")

    result = execute_db_action(
        CREATE_APPLICATION_TABLE,
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult
    )
    if result.success:
        logger.info("Applications table created successfully")
    else:
        logger.error(f"Failed to create applications table: {result.message}")


if __name__ == "__main__":
    create_tables()
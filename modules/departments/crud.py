
# modules/departments/crud.py
from fastapi import HTTPException
from db.postgresql import execute_db_action
from core.schemas import ServiceResult
from core.responses import ErrorMessage
from dependencies.logger import Logger
from .models import (
    CREATE_DEPARTMENTS_TABLE,
    GET_DEPARTMENTS_WITH_COUNTS,
    GET_DEPARTMENT_BY_ID,
    INSERT_DEPARTMENT,
    UPDATE_DEPARTMENT,
    DELETE_DEPARTMENT
)

logger = Logger(name="DepartmentsCRUD", level="INFO")


def init_tables() -> None:
    """Initialize mh_departments table if not exists."""
    res = execute_db_action(CREATE_DEPARTMENTS_TABLE, commit=True, ServiceResult=ServiceResult)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    logger.info("Departments table verified or created successfully.")


def create_department(payload, current_user: dict):
    """
    Create a new department and record who created it.
    """
    user_id = getattr(current_user, "user_id", None) or current_user.get("user_id") if current_user else None

    query = """
    INSERT INTO mh_departments (name, description, created_by, updated_by)
    VALUES (%s, %s, %s, %s)
    RETURNING id;
    """
    params = (payload.name, payload.description, user_id, user_id)

    res = execute_db_action(
        query,
        params=params,
        fetchone=True,
        commit=True,
        ServiceResult=ServiceResult,
        logger=logger,
    )

    if not res.success:
        logger.error(f"Department creation failed: {res.message}")
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

    dept_id = res.data.get("id") if isinstance(res.data, dict) else res.data[0]
    logger.info(f"Department {dept_id} created by user {user_id}")

    # Fetch complete department with total_jobs count
    created = get_department(dept_id)
    return created or {"id": dept_id, "name": payload.name, "description": payload.description, "total_jobs": 0}


def list_departments():
    """Fetch all departments with total_jobs count."""
    res = execute_db_action(GET_DEPARTMENTS_WITH_COUNTS, fetchall=True, ServiceResult=ServiceResult, logger=logger)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    return res.data


def get_department(dept_id: int):
    """Retrieve a specific department by ID."""
    res = execute_db_action(GET_DEPARTMENT_BY_ID, params=(dept_id,), fetchone=True, ServiceResult=ServiceResult, logger=logger)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    return res.data


def update_department(dept_id: int, payload, current_user: dict):
    """
    Update a department and record who updated it.
    """
    user_id = getattr(current_user, "user_id", None) or current_user.get("user_id") if current_user else None

    query = """
    UPDATE mh_departments
    SET name = %s,
        description = %s,
        updated_by = %s,
        updated_at = CURRENT_TIMESTAMP
    WHERE id = %s
    RETURNING id;
    """
    params = (payload.name, payload.description, user_id, dept_id)

    res = execute_db_action(
        query,
        params=params,
        fetchone=True,
        commit=True,
        ServiceResult=ServiceResult,
        logger=logger,
    )

    if not res.success:
        logger.error(f"Failed to update department {dept_id}: {res.message}")
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

    if not res.data:
        return None

    logger.info(f"Department {dept_id} updated by user {user_id}")
    return get_department(dept_id)


def delete_department(dept_id: int) -> None:
    """Delete a department by ID."""
    res = execute_db_action(DELETE_DEPARTMENT, params=(dept_id,), commit=True, ServiceResult=ServiceResult, logger=logger)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    logger.info(f"Department {dept_id} deleted successfully.")

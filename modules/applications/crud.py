from fastapi import HTTPException
from db.postgresql import execute_db_action, async_execute_db_action
from core.responses import ErrorMessage, NotFoundError, ConflictError, ValidationError, AuthorizationError
from .models import (
    INSERT_APPLICATION_QUERY,
    GET_APPLICATIONS_QUERY,
    GET_APPLICATION_BY_ID_QUERY,
    GET_STATUS_DATA,
    STATUS_FOR_APPLICATION,
    UPDATE_APPLICATION_QUERY,
    UPDATE_APPLICATION_FOR_OWNER_QUERY,
    GET_APPLICATION_UPDATE_FIELDS_BY_ID,
    GET_APPLICATION_UPDATE_FIELDS_BY_ID_FOR_USER,
    APPLICATION_EXISTS_BY_ID,
    UPDATE_APPLICATION_STATUS_QUERY,
    UPDATE_APPLICATION_STATUS_FOR_OWNER_QUERY,
    DELETE_APPLICATION_QUERY,
    COUNT_APPLICATIONS_QUERY,
    GET_APPLICATIONS_BY_CANDIDATE_QUERY,
    build_application_filters,
    generate_application_id,
    GET_ALL_INTERVIEW_BY_APPLICATION_ID,
    GET_APPLICATION_VIEW_QUERY,
    GET_APPLICATION_TIMELINE_QUERY,
    UPDATE_APP_STATUS_SQL,
    UPDATE_APP_STATUS_FOR_OWNER_SQL,
    APP_STATUS_OWNERSHIP_FOR_USER_SQL,
    GET_APP_STATUS_BY_ID_SQL,
    build_list_applications_for_score_reprocess_query,
    UPDATE_APPLICATION_AI_SCORE_FIELDS_QUERY,
    CREATE_APPLICATION_TABLE,
    )
from .schemas import CreateApplicationRequest, UpdateApplicationRequest, ApplicationResponse
from core.schemas import TokenData,ServiceResult
from typing import Any, Dict, Optional, List
import asyncio
import json
from modules.resume.crud import compare_resume_with_jd
from dependencies.logger import Logger
from modules.candidate.models import (
    GET_PRIMARY_RESUME_QUERY,
    GET_RESUME_BY_ID_QUERY,
)
from core.config import settings
from datetime import datetime, timezone
from core import mailer

logger = Logger(name="applications CRUD", level="INFO")

# Default initial status when creating an application (not from user input)
DEFAULT_INITIAL_STATUS_ID = 1
DEFAULT_INITIAL_REMARK = "Application has been received"

# Resume comparison: try once + 2 retries (3 attempts total); if all fail, create app with score=0, match_level="Pending"
COMPARE_RESUME_MAX_ATTEMPTS = 3
MATCH_LEVEL_PENDING = "Pending"
# Seconds to wait before retrying after a failure (e.g. timeout)
COMPARE_RESUME_RETRY_DELAY_SEC = 2


async def update_application_patch(
    application_id: str,
    application_data: UpdateApplicationRequest,
    user_id: Optional[str] = None
) -> ServiceResult:

    if user_id is None:
        return ServiceResult(success=False, message="User ID is required")

    try:
        # Only fields sent by client (PATCH behavior)
        update_dict = application_data.model_dump(exclude_unset=True)

        if not update_dict:
            return ServiceResult(success=False, message="No fields provided for update")

        # Optional: enforce allowed fields (recommended)
        ALLOWED_FIELDS = {
            "job_id", "status_id", "cover_letter", "notes", "score",
            "progress", "priority", "match_level",
            "matching_skills", "missing_skills", "recommendation",
            "user_id", "candidate_id", "recruiter_id", "candidate_resume_id"
        }

        update_dict = {k: v for k, v in update_dict.items() if k in ALLOWED_FIELDS}

        if not update_dict:
            return ServiceResult(success=False, message="No valid fields provided for update")

        # Auto-update timestamp
        update_dict["updated_at"] = datetime.now(timezone.utc)

        # Build dynamic SQL
        set_clause = ", ".join(f"{k} = %s" for k in update_dict.keys())
        values = list(update_dict.values())
        values.append(application_id)

        query = f"""
        UPDATE mh_applications
        SET {set_clause}
        WHERE id = %s
        RETURNING *
        """

        result = await async_execute_db_action(
            query=query,
            params=tuple(values),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not result.success:
            return result

        logger.info(f"Application {application_id} updated by user {user_id}")

        return ServiceResult(
            success=True,
            message="Application updated successfully",
            data={
                "updated_fields": update_dict
                # "application": result.data
            }
        )

    except Exception as e:
        logger.error(f"Error updating application {application_id}: {str(e)}")
        return ServiceResult(
            status_code=400,
            success=False,
            message=str(e)
        )


def init_tables() -> None:
    """Initialize applications table if it doesn't exist."""
    res = execute_db_action(CREATE_APPLICATION_TABLE, commit=True, ServiceResult=ServiceResult)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    logger.info("application table verified or created successfully.")

async def create_application(
    application_data: CreateApplicationRequest,
    current_user: str,
    initial_remark: Optional[str] = None,
    initial_status_id: int = 1,
):
    """
    Create a new application, compare resume with job description,
    and add a single initial application status (status_id=1, remark='Application Received').
    """
    try:
        logger.info(f"Starting application creation for user_id={current_user}, job_id={application_data.job_id}")

        # Check duplicate application
        check_query = "SELECT id FROM mh_applications WHERE job_id = %s AND user_id = %s and status_id !='17'"
        existing = await async_execute_db_action(
            check_query,
            (application_data.job_id, current_user),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if existing.success and existing.data:
            logger.warning(f"User {current_user} already applied for job {application_data.job_id}")
            raise ConflictError(ErrorMessage.DUPLICATE_APPLICATION)

        application_id = generate_application_id()
        logger.info(f"Generated new application_id={application_id}")

        # Fetch candidate id
        candidate_query = "SELECT id FROM mh_candidates WHERE user_id = %s"
        candidate_res = await async_execute_db_action(
            candidate_query,
            (current_user,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not candidate_res.success or not candidate_res.data:
            logger.error(f"Candidate not found for user_id={current_user}")
            raise NotFoundError(ErrorMessage.CANDIDATE_NOT_FOUND)
        candidate_id = candidate_res.data["id"]

        # Resolve resume: use resume_id if provided, else primary from mh_candidate_resumes
        resume_url = None
        candidate_resume_id = None
        if getattr(application_data, "resume_id", None):
            row = await async_execute_db_action(
                GET_RESUME_BY_ID_QUERY,
                (application_data.resume_id, candidate_id),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            if not row.success or not row.data:
                raise ValidationError("Invalid resume_id or resume does not belong to you")
            resume_url = row.data["resume_url"]
            candidate_resume_id = str(row.data["id"])
        else:
            row = await async_execute_db_action(
                GET_PRIMARY_RESUME_QUERY,
                (candidate_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            if not row.success or not row.data:
                logger.info(f"Resume not uploaded | user_id={current_user}, job_id={application_data.job_id}")
                raise ValidationError(ErrorMessage.MISSING_REQUIRED_FIELD)
            resume_url = row.data["resume_url"]
            candidate_resume_id = str(row.data["id"])

        # Build absolute URL for resume comparison (stored value may be relative path)
        if resume_url and not resume_url.startswith("http"):
            base = settings.resume_fetch_base_url
            resume_url = base + (resume_url if resume_url.startswith("/") else "/" + resume_url)

        # Compare resume with job description (retry up to 2 times on failure)
        comparison_result = None
        for attempt in range(1, COMPARE_RESUME_MAX_ATTEMPTS + 1):
            logger.info(
                "Resume comparison attempt",
                application_id=application_id,
                job_id=application_data.job_id,
                user_id=current_user,
                attempt=attempt,
                max_attempts=COMPARE_RESUME_MAX_ATTEMPTS,
            )
            comparison_result = await compare_resume_with_jd(resume_url, application_data.job_id)
            if comparison_result.success:
                logger.info(
                    "Resume comparison succeeded",
                    application_id=application_id,
                    job_id=application_data.job_id,
                    attempt=attempt,
                    score=(comparison_result.data or {}).get("score"),
                    match_level=(comparison_result.data or {}).get("match_level"),
                )
                break
            failure_message = getattr(comparison_result, "message", "unknown")
            logger.warning(
                "Resume comparison attempt failed, will retry if attempts remain",
                application_id=application_id,
                job_id=application_data.job_id,
                attempt=attempt,
                max_attempts=COMPARE_RESUME_MAX_ATTEMPTS,
                failure_reason=failure_message,
            )
            if attempt < COMPARE_RESUME_MAX_ATTEMPTS:
                logger.info(
                    "Resume comparison retry delay",
                    application_id=application_id,
                    delay_sec=COMPARE_RESUME_RETRY_DELAY_SEC,
                )
                await asyncio.sleep(COMPARE_RESUME_RETRY_DELAY_SEC)
        if not comparison_result or not comparison_result.success:
            score = 0
            match_level = MATCH_LEVEL_PENDING
            matching_skills = json.dumps([])
            missing_skills = json.dumps([])
            recommendation = None
            logger.info(
                "Resume comparison failed after all attempts; creating application with score=0 and match_level=Pending",
                application_id=application_id,
                job_id=application_data.job_id,
                user_id=current_user,
                score=0,
                match_level=MATCH_LEVEL_PENDING,
            )
        else:
            data = comparison_result.data or {}
            # Normalize score: ensure int 0-100 (AI may return None, float, or wrong key)
            score_raw = data.get("score") or data.get("total_score_pct")
            if score_raw is not None:
                try:
                    score = max(0, min(100, int(float(score_raw))))
                except (TypeError, ValueError):
                    score = 0
            else:
                score = 0
            match_level = data.get("match_level")
            matching_skills = json.dumps(data.get("matching_skills") or [])
            missing_skills = json.dumps(data.get("missing_skills") or [])
            recommendation = data.get("recommendation")
            logger.info(
                "Resume comparison result applied",
                application_id=application_id,
                job_id=application_data.job_id,
                score=score,
                match_level=match_level,
            )

        # Insert application record
        logger.info(
            "Inserting application record",
            application_id=application_id,
            job_id=application_data.job_id,
            user_id=current_user,
            score=score,
            match_level=match_level,
        )
        response = await async_execute_db_action(
            INSERT_APPLICATION_QUERY,
            (
                application_id,
                application_data.job_id,
                current_user,
                candidate_id,
                candidate_resume_id,
                1,
                application_data.cover_letter,
                score,
                match_level,
                matching_skills,
                missing_skills,
                recommendation
            ),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if response.success:
            logger.info(f"Application created successfully for user_id={current_user}, job_id={application_data.job_id}")

            remark_response = await async_execute_db_action(
                ADD_REMARK_SQL,
                (application_id, DEFAULT_INITIAL_STATUS_ID, DEFAULT_INITIAL_REMARK, current_user),
                commit=True,
                logger=logger,
                ServiceResult=ServiceResult
            )

            initial_status = None
            if remark_response.success and remark_response.data:
                logger.info(f"Initial status added for application_id={application_id}")
                r = remark_response.data
                initial_status = {
                    "id": r.get("id"),
                    "app_id": r.get("app_id"),
                    "status_id": r.get("status_id"),
                    "remark": r.get("remarks") or r.get("remark", ""),
                    "user_id": r.get("created_by"),
                    "created_at": r.get("created_at"),
                }
            elif not remark_response.success:
                logger.error(f"Failed to add initial status for application_id={application_id}: {remark_response.message}")

            return {"application": response.data, "initial_status": initial_status}

        # Handle DB errors
        logger.error(f"Database insert failed: {response.message}")
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

    except HTTPException as http_exc:
        logger.error(f"Application failed: {http_exc.detail}")
        raise http_exc

    except Exception as e:
        logger.error(f"Unexpected error while creating application: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=ErrorMessage.INTERNAL_ERROR)

# =================================================================================

async def get_all_applications(
    current_user: TokenData,
    status: Optional[str] = None,
    score: Optional[int] = None,
    search: Optional[str] = None,
    job_title: Optional[str] = None,
    only_my_applications: bool = False,
    page: Optional[int] = 1,
    page_size: Optional[int] = 10
) -> dict:
    """Get all applications with filters and pagination (optimized single query)."""
    try:
        logger.info(
            f"Fetching applications | user={current_user} | "
            f"status={status}, score={score}, search={search}, "
            f"only_my={only_my_applications}, page={page}, page_size={page_size}"
        )

        # ---------- PAGINATION ----------
        page = max(page or 1, 1)
        page_size = max(page_size or 10, 1)
        offset = (page - 1) * page_size

        # ---------- BUILD FILTERS ----------
        filters, params = build_application_filters(
            status=status,
            score=score,
            search=search,
            user_id=current_user if only_my_applications else None,
            job_title=job_title
        )

        # ---------- SINGLE OPTIMIZED QUERY ----------
        query = GET_APPLICATIONS_QUERY.format(filters=filters)
        
        params.extend([page_size, offset])

        result = await async_execute_db_action(
            query,
            params,
            fetchall=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not result or not result.success:
            return {
                "success": False,
                "message": result.message if result else "Database error",
                "data": [],
                "total_count": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0
            }

        rows = result.data or []

        # ---------- EXTRACT TOTAL COUNT ----------
        total_count = rows[0]["total_count"] if rows else 0
        total_pages = (total_count + page_size - 1) // page_size if total_count else 0

        # Remove total_count from individual rows
        for row in rows:
            row.pop("total_count", None)

        return {
            "success": True,
            "message": "Applications fetched successfully",
            "data": rows,
            "total_count": total_count,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages
        }

    except Exception as e:
        logger.error(f"Error while fetching applications: {repr(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch applications",
            "data": [],
            "total_count": 0,
            "page": page or 1,
            "page_size": page_size or 0,
            "total_pages": 0
        }






# =================================================================================

async def get_application_details_by_id(application_id: str, user_id: Optional[str] = None):
    """Get application details by ID (with role-based access)."""
    try:
        logger.info(
            f"Fetching application details | application_id={application_id} | user_id_filter={user_id}"
        )

        # Start from your base query
        query = GET_APPLICATION_BY_ID_QUERY.strip()
        params = [application_id]

        if user_id:
            query += " AND a.user_id = %s"
            params.append(user_id)
            logger.debug(f"Applying user filter for user_id={user_id}")

        logger.debug(f"Executing query: {query}")
        logger.debug(f"With parameters: {params}")

        response = await async_execute_db_action(
            query,
            tuple(params),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not response.success:
            logger.error(f"Failed to fetch application {application_id}: {response.message}")
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

        if not response.data:
            logger.warning(f"No application found for application_id={application_id}")
            raise NotFoundError(ErrorMessage.APPLICATION_NOT_FOUND)

        logger.info(f"Successfully fetched application details for application_id={application_id}")

        base = (settings.BACKEND_URL or "http://localhost:8000").rstrip("/")
        url = response.data.get("resume_url")
        response.data["resume_url"] = (
            base + url
            if url and url.startswith("/")
            else url
        )
        return response.data

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Database error while fetching application_id={application_id}: {str(e)}",
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)



async def update_application(
    application_id: str,
    application_data: UpdateApplicationRequest,
    user_id: str,
    enforce_owner_user_id: Optional[str] = None,
) -> ApplicationResponse:
    """
    Update an existing application.

    Uses a minimal SELECT (status_id, cover_letter, priority) instead of the heavy
    GET_APPLICATION_BY_ID join. When enforce_owner_user_id is set, ownership is
    enforced in SQL (SELECT + UPDATE both filter by user_id).
    """
    try:
        logger.info(f"Starting update for application_id={application_id}")

        if enforce_owner_user_id is not None:
            existing = await async_execute_db_action(
                GET_APPLICATION_UPDATE_FIELDS_BY_ID_FOR_USER,
                (application_id, enforce_owner_user_id),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )
            if not existing.success or not existing.data:
                exists = await async_execute_db_action(
                    APPLICATION_EXISTS_BY_ID,
                    (application_id,),
                    fetchone=True,
                    logger=logger,
                    ServiceResult=ServiceResult,
                )
                if exists.success and exists.data:
                    raise AuthorizationError(
                        message="You can only update your own applications."
                    )
                logger.warning(
                    f"Application not found for update | application_id={application_id}"
                )
                raise NotFoundError(ErrorMessage.APPLICATION_NOT_FOUND)
        else:
            existing = await async_execute_db_action(
                GET_APPLICATION_UPDATE_FIELDS_BY_ID,
                (application_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )
            if not existing.success or not existing.data:
                logger.warning(
                    f"Application not found for update | application_id={application_id}"
                )
                raise NotFoundError(ErrorMessage.APPLICATION_NOT_FOUND)

        existing_data = existing.data

        status_id = (
            application_data.status_id if application_data.status_id else existing_data.get("status_id")
        )
        cover_letter = application_data.cover_letter or existing_data.get("cover_letter")
        recruiter_id = application_data.recruiter_id or user_id

        priority = (
            application_data.priority.value if application_data.priority else existing_data.get("priority")
        )

        logger.debug(
            f"Prepared update data for application_id={application_id} | "
            f"status_id={status_id}, priority={priority}"
        )

        if enforce_owner_user_id is not None:
            response = await async_execute_db_action(
                UPDATE_APPLICATION_FOR_OWNER_QUERY,
                (
                    status_id,
                    cover_letter,
                    priority,
                    recruiter_id,
                    application_id,
                    enforce_owner_user_id,
                ),
                commit=True,
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )
        else:
            response = await async_execute_db_action(
                UPDATE_APPLICATION_QUERY,
                (
                    status_id,
                    cover_letter,
                    priority,
                    recruiter_id,
                    application_id,
                ),
                commit=True,
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )

        if not response.success:
            logger.error(f"Failed to update application {application_id}: {response.message}")
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

        if not response.data:
            logger.warning(
                f"Update returned no row for application_id={application_id} "
                f"(enforce_owner={enforce_owner_user_id is not None})"
            )
            raise NotFoundError(ErrorMessage.APPLICATION_NOT_FOUND)

        logger.info(f"Successfully updated application {application_id}")
        return response.data

    except HTTPException as e:
        logger.warning(f" HTTPException during update for application_id={application_id}: {e.detail}")
        raise
    except Exception as e:
        logger.error(
            f"Unexpected error during update for application_id={application_id}: {str(e)}",
            exc_info=True
        )
        raise HTTPException(status_code=400, detail=ErrorMessage.INTERNAL_ERROR)


# ===========================================================================

async def update_application_status(
    application_id: str,
    status_id: int,
    user_id: str,
    remark: Optional[str] = None,
):
    """
    Update an application's current status (mh_applications.status_id) and optionally
    add a status/remark row to mh_app_status for audit.
    """
    from .models import ADD_REMARK_SQL
    # Update mh_applications.status_id
    response = await async_execute_db_action(
        UPDATE_APPLICATION_STATUS_QUERY,
        (status_id, application_id),
        fetchone=True,
        commit=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    if not response.success or not response.data:
        return None
    if remark is not None:
        await async_execute_db_action(
            ADD_REMARK_SQL,
            (application_id, status_id, remark or "", user_id),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
    return response.data


async def delete_application(application_id: str, user_id: str):
    """Delete an application."""
    try:
        logger.info(f"Starting deletion process for application_id={application_id}")

        # Step 1: Check if the application exists
        existing = await async_execute_db_action(
            GET_APPLICATION_BY_ID_QUERY,
            (application_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not existing.success:
            logger.error(f"Failed to fetch application before deletion | application_id={application_id}: {existing.message}")
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

        if not existing.data:
            logger.warning(f"Application not found | application_id={application_id}")
            raise NotFoundError(ErrorMessage.APPLICATION_NOT_FOUND)

        logger.debug(f"Fetched existing application data before deletion: {existing.data}")

        # Step 2: Delete the application
        response = await async_execute_db_action(
            DELETE_APPLICATION_QUERY,
            (application_id,),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not response.success:
            logger.error(f"Failed to delete application {application_id}: {response.message}")
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

        logger.info(f"Successfully deleted application_id={application_id}")
        
        return {"detail": ErrorMessage.DELETED}

    except HTTPException as e:
        logger.warning(f"HTTPException during delete_application | application_id={application_id}: {e.detail}")
        raise
    except Exception as e:
        logger.error(
            f"Unexpected error during deletion | application_id={application_id}: {str(e)}",
            exc_info=True
        )
        raise HTTPException(status_code=400, detail=ErrorMessage.INTERNAL_ERROR)


async def withdraw_application(application_id: str, user_id: str, user_type: str) -> dict:
    """
    Withdraw an application - candidate can withdraw their own application.
    Completely removes the application from database.
    """
    try:
        logger.info(f"Withdrawal request | application_id={application_id}, user_id={user_id}")

        existing = await async_execute_db_action(
            "SELECT id, user_id FROM mh_applications WHERE id = %s",
            (application_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not existing.success or not existing.data:
            logger.warning(f"Application not found for withdrawal | application_id={application_id}")
            return {"success": False, "message": "Application not found", "status_code": 404}

        application_user_id = str(existing.data.get("user_id"))
        
        if application_user_id != user_id:
            logger.warning(f"Unauthorized withdrawal attempt | application_id={application_id}, user_id={user_id}")
            return {"success": False, "message": "You can only withdraw your own applications", "status_code": 403}

        delete_status_response = await async_execute_db_action(
            "DELETE FROM mh_app_status WHERE app_id = %s",
            (application_id,),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not delete_status_response.success:
            logger.error(f"Failed to delete application status history | application_id={application_id}")

        delete_response = await async_execute_db_action(
            DELETE_APPLICATION_QUERY,
            (application_id,),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not delete_response.success:
            logger.error(f"Failed to withdraw application | application_id={application_id}: {delete_response.message}")
            return {"success": False, "message": "Failed to withdraw application", "status_code": 500}

        logger.info(f"Application withdrawn successfully | application_id={application_id}, user_id={user_id}")
        return {"success": True, "message": "Application withdrawn successfully"}

    except Exception as e:
        logger.error(f"Error during withdrawal | application_id={application_id}: {str(e)}", exc_info=True)
        return {"success": False, "message": "Internal error during withdrawal", "status_code": 500}


def get_status_list(db):
    """Get all status for an application."""
    rows = db.fetch_all(GET_STATUS_DATA, )
    return [
        {
            "id": r["id"],
            "status": r["status"]
        }
        for r in rows
    ]

# ===========================================================================

import json
from .models import (
    ADD_REMARK_SQL,
    ADD_REMARK_FOR_OWNER_SQL,
    GET_REMARKS_SQL,
    UPDATE_APPLICATION_STATUS_QUERY,
    UPDATE_APPLICATION_STATUS_FOR_OWNER_QUERY,
)
from core.schemas import ServiceResult
from db.postgresql import execute_db_action, async_execute_db_action  

async def add_remark_crud(
    db,
    app_id: str,
    current_user: str,
    remark: str = None,
    status_id: int = 1,
    enforce_owner_user_id: Optional[str] = None,
    send_rejection_email_flag: bool = False,
    candidate_feedback: str = None,
):
    # Optional: if remark is None, you can store it as empty string
    remark_to_save = remark if remark is not None else ""

    if enforce_owner_user_id is not None:
        response = await async_execute_db_action(
            ADD_REMARK_FOR_OWNER_SQL,
            (status_id, remark_to_save, current_user, app_id, enforce_owner_user_id),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
    else:
        response = await async_execute_db_action(
            ADD_REMARK_SQL,
            (app_id, status_id, remark_to_save, current_user),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )

    if not response.success or not response.data:
        if enforce_owner_user_id is not None:
            exists = await async_execute_db_action(
                APPLICATION_EXISTS_BY_ID,
                (app_id,),
                fetchone=True,
                commit=False,
                logger=logger,
                ServiceResult=ServiceResult,
            )
            if exists.success and exists.data:
                raise HTTPException(
                    status_code=403,
                    detail="You can only update status of your own applications.",
                )
            raise HTTPException(status_code=404, detail="Application not found")
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

    # Also update the application's current status_id in mh_applications
    if enforce_owner_user_id is not None:
        update_response = await async_execute_db_action(
            UPDATE_APPLICATION_STATUS_FOR_OWNER_QUERY,
            (status_id, app_id, enforce_owner_user_id),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
    else:
        update_response = await async_execute_db_action(
            UPDATE_APPLICATION_STATUS_QUERY,
            (status_id, app_id),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )

    if not update_response.success:
        logger.warning(f"Failed to update application status_id for app_id={app_id}")

    REJECTION_STATUSES = {14, 15}
    if status_id in REJECTION_STATUSES and send_rejection_email_flag:
        logger.info(f"Inititating Send Rejection Email flow for | application_id={app_id}")
        await mailer.send_rejection_email(
            application_id=app_id,
            candidate_feedback=candidate_feedback,
        )
        
    result = response.data
    return {
        "id": result["id"],
        "app_id": result["app_id"],
        "status_id": result["status_id"],
        "remark": result["remarks"],
        "user_id": result["created_by"],
        "created_at": result["created_at"]
    }

async def get_remarks_crud(db, app_id: str):
    response = await async_execute_db_action(
        GET_REMARKS_SQL,
        (app_id,),
        fetchall=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult
    )

    if not response.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

    # Map results to API format
    return [
        {
            "id": r["id"],
            "app_id": r["app_id"],
            "remark": r["remark"],
            "status": r["status"],
            "created_by": r["created_by"],
            "created_at": r["created_at"]
        }
        for r in response.data
    ]


async def patch_app_status_crud(
    status_record_id: str,
    status_id: Optional[int] = None,
    remarks: Optional[str] = None,
    enforce_owner_user_id: Optional[str] = None,
):
    """
    Update a single row in mh_app_status by application_id (app_id) and status record id.
    At least one of status_id or remarks must be provided.

    When enforce_owner_user_id is set, the UPDATE joins mh_applications and only updates
    if that application belongs to the given user (single round-trip for ownership).
    """
    if status_id is None and remarks is None:
        raise HTTPException(
            status_code=400,
            detail="At least one of status_id or remarks must be provided.",
        )
    if enforce_owner_user_id is not None:
        response = await async_execute_db_action(
            UPDATE_APP_STATUS_FOR_OWNER_SQL,
            (status_id, remarks, status_record_id, enforce_owner_user_id),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
    else:
        response = await async_execute_db_action(
            UPDATE_APP_STATUS_SQL,
            (status_id, remarks, status_record_id),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
    if not response.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    if not response.data:
        # No row updated: either id doesn't exist or app_id doesn't match
        check = await async_execute_db_action(
            GET_APP_STATUS_BY_ID_SQL,
            (status_record_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
        if enforce_owner_user_id is not None:
            if not check.success or not check.data:
                raise HTTPException(
                    status_code=404,
                    detail="Status record not found",
                )
            own = await async_execute_db_action(
                APP_STATUS_OWNERSHIP_FOR_USER_SQL,
                (status_record_id, enforce_owner_user_id),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )
            if own.success and own.data:
                raise HTTPException(
                    status_code=400,
                    detail="Status record could not be updated.",
                )
            raise HTTPException(
                status_code=403,
                detail="You can only update status of your own applications.",
            )
        if check.success and check.data:
            raise HTTPException(
                status_code=404,
                detail="Status record exists but does not belong to this application. Check application_id.",
            )
        raise HTTPException(
            status_code=404,
            detail="Status record not found. Check that id is a valid mh_app_status id and application_id matches app_id.",
        )
    row = response.data
    return {
        "id": row["id"],
        "app_id": row["app_id"],
        "status_id": row["status_id"],
        "remarks": row.get("remarks") or row.get("remark", ""),
        "created_at": row["created_at"],
        "created_by": row["created_by"],
    }

async def get_status_record_by_id(status_record_id: str) -> Optional[dict]:
    """Get a single mh_app_status record by its ID (returns id and app_id)."""
    result = await async_execute_db_action(
        GET_APP_STATUS_BY_ID_SQL,
        (status_record_id,),
        fetchone=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    if result.success and result.data:
        return result.data
    return None


def get_interviews_by_application(db, application_id: str) -> list:
    rows = db.fetch_all(GET_ALL_INTERVIEW_BY_APPLICATION_ID, {"application_id": application_id})
    # convert to dict if needed
    return [dict(row) for row in rows]


async def get_application_view(application_id: str):
    """Get complete application view with candidate data."""
    try:
        logger.info(f"Fetching application view for application_id={application_id}")
        
        # Get main application data
        response = await async_execute_db_action(
            GET_APPLICATION_VIEW_QUERY,
            (application_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        
        if not response.success or not response.data:
            logger.warning(f"Application not found: {application_id}")
            return None
            
        return response.data
        
    except Exception as e:
        logger.error(f"Error fetching application view: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=ErrorMessage.INTERNAL_ERROR)


async def get_application_timeline(application_id: str):
    """Get status timeline for an application."""
    try:
        logger.info(f"Fetching timeline for application_id={application_id}")
        
        response = await async_execute_db_action(
            GET_APPLICATION_TIMELINE_QUERY,
            (application_id,),
            fetchall=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        
        if not response.success:
            logger.error(f"Failed to fetch timeline: {response.message}")
            return []
            
        return response.data or []
        
    except Exception as e:
        logger.error(f"Error fetching timeline: {str(e)}", exc_info=True)
        return []


def _resolve_reprocess_lookback_hours(lookback_hours: Optional[float]) -> float:
    """<= 0 disables the time window (uses settings default when lookback_hours is None)."""
    if lookback_hours is not None:
        return float(lookback_hours)
    return float(settings.APPLICATION_SCORE_REPROCESS_LOOKBACK_HOURS)


def _normalize_reprocess_comparison_payload(data: Dict[str, Any]) -> tuple:
    """Mirror create_application normalization for successful compare_resume_with_jd."""
    score_raw = (
        data.get("score")
        if data.get("score") is not None
        else data.get("total_score_pct")
        or data.get("compatibility_score")
        or data.get("match_score")
    )
    if score_raw is not None:
        try:
            score = max(0, min(100, int(float(score_raw))))
        except (TypeError, ValueError):
            score = 0
    else:
        score = 0
    match_level = data.get("match_level")
    matching_skills = json.dumps(data.get("matching_skills") or [])
    missing_skills = json.dumps(data.get("missing_skills") or [])
    recommendation = data.get("recommendation")
    return score, match_level, matching_skills, missing_skills, recommendation


async def _reprocess_resolve_resume_url(
    candidate_id: str, candidate_resume_id: Optional[str]
) -> Optional[str]:
    if candidate_resume_id:
        row = await async_execute_db_action(
            GET_RESUME_BY_ID_QUERY,
            (candidate_resume_id, candidate_id),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
        if row.success and row.data:
            return row.data.get("resume_url")
        return None
    row = await async_execute_db_action(
        GET_PRIMARY_RESUME_QUERY,
        (candidate_id,),
        fetchone=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    if row.success and row.data:
        return row.data.get("resume_url")
    return None


def _reprocess_absolute_resume_url(resume_url: Optional[str]) -> Optional[str]:
    if not resume_url:
        return None
    if resume_url.startswith("http"):
        return resume_url
    base = settings.resume_fetch_base_url
    return base + (resume_url if resume_url.startswith("/") else "/" + resume_url)


async def reprocess_application_scores(
    *,
    lookback_hours: Optional[float] = None,
    only_pending_match: Optional[bool] = None,
) -> Dict[str, Any]:
    """Re-compare resumes for matching applications and persist AI score fields. Called from POST /applications/reprocess-scores (admin/manager)."""
    if only_pending_match is None:
        only_pending_match = settings.APPLICATION_SCORE_REPROCESS_ONLY_PENDING_MATCH

    effective_lb = _resolve_reprocess_lookback_hours(lookback_hours)
    use_time_filter = effective_lb > 0

    query = build_list_applications_for_score_reprocess_query(
        only_pending_match=only_pending_match,
        include_created_after=use_time_filter,
    )
    list_params: tuple = (float(effective_lb),) if use_time_filter else ()
    listed = await async_execute_db_action(
        query,
        params=list_params,
        fetchall=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    if not listed.success:
        logger.error(f"Score reprocess list query failed: {listed.message}")
        return {
            "success": False,
            "examined": 0,
            "updated": 0,
            "failed": 0,
            "skipped_no_resume": 0,
            "lookback_hours": effective_lb if use_time_filter else None,
            "time_filter_disabled": not use_time_filter,
            "errors": [listed.message or "List query failed"],
            "query_error": listed.message,
        }
    rows: List[Dict[str, Any]] = listed.data or []
    total = len(rows)
    updated = 0
    failed = 0
    skipped = 0
    errors: List[str] = []

    logger.info(
        "Score reprocess started",
        candidates=total,
        only_pending_match=only_pending_match,
        lookback_hours=effective_lb if use_time_filter else None,
        time_filter_disabled=not use_time_filter,
    )

    for row in rows:
        app_id = str(row["id"])
        job_id = str(row["job_id"])
        candidate_id = str(row["candidate_id"])
        candidate_resume_id = row.get("candidate_resume_id")
        resume_id = str(candidate_resume_id) if candidate_resume_id is not None else None

        resume_url = await _reprocess_resolve_resume_url(candidate_id, resume_id)
        resume_url = _reprocess_absolute_resume_url(resume_url)
        if not resume_url:
            skipped += 1
            msg = f"{app_id}: no resume URL"
            logger.warning("Score reprocess skipped", reason=msg)
            if len(errors) < 30:
                errors.append(msg)
            continue

        comparison_result = None
        for attempt in range(1, COMPARE_RESUME_MAX_ATTEMPTS + 1):
            comparison_result = await compare_resume_with_jd(resume_url, job_id)
            if comparison_result.success:
                break
            if attempt < COMPARE_RESUME_MAX_ATTEMPTS:
                await asyncio.sleep(COMPARE_RESUME_RETRY_DELAY_SEC)

        if not comparison_result or not comparison_result.success:
            failed += 1
            msg = f"{app_id}: compare failed — {getattr(comparison_result, 'message', 'unknown')}"
            logger.warning("Score reprocess compare failed", application_id=app_id, job_id=job_id)
            if len(errors) < 30:
                errors.append(msg)
            continue

        data = comparison_result.data or {}
        score, match_level, matching_skills, missing_skills, recommendation = (
            _normalize_reprocess_comparison_payload(data)
        )
        if match_level is None:
            match_level = MATCH_LEVEL_PENDING

        up = await async_execute_db_action(
            UPDATE_APPLICATION_AI_SCORE_FIELDS_QUERY,
            (score, match_level, matching_skills, missing_skills, recommendation, app_id),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
        if up.success and up.data:
            updated += 1
            logger.info(
                "Score reprocess updated row",
                application_id=app_id,
                job_id=job_id,
                score=score,
                match_level=match_level,
            )
        else:
            failed += 1
            msg = f"{app_id}: DB update failed"
            if len(errors) < 30:
                errors.append(msg)

    hint = None
    if total == 0 and use_time_filter:
        hint = (
            f"No rows matched (window {effective_lb}h). "
            "Try lookback_hours=0 or increase hours; filters: score 0"
            + (", Pending match" if only_pending_match else "")
            + "."
        )

    summary = {
        "success": True,
        "examined": total,
        "updated": updated,
        "failed": failed,
        "skipped_no_resume": skipped,
        "lookback_hours": effective_lb if use_time_filter else None,
        "time_filter_disabled": not use_time_filter,
        "errors": errors,
        "hint": hint,
    }
    logger.info(
        "Score reprocess finished",
        **{k: v for k, v in summary.items() if k != "errors"},
    )
    return summary



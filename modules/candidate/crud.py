"""
Candidate CRUD Operations
Handles all database operations for candidate profile management.
"""
import math
import json
import asyncio
import uuid
from typing import Optional, Any, Dict
from urllib.parse import urlparse, parse_qs

import httpx
from fastapi import UploadFile, HTTPException
from fastapi.responses import Response
from psycopg2.extras import Json

from db.postgresql import execute_db_action, async_execute_db_action
from modules.ai_automation.extract_data import extract_data
from modules.resume.prompts import EXTRACT_DATA_FROM_RESUME
from modules.utils.s3_upload import s3_upload_service
from modules.utils.resum import build_share_resume_url as _build_share_resume_url
from core.schemas import ServiceResult
from core.config import settings
from core.responses import ErrorMessage, NotFoundError
from dependencies.logger import Logger
from .schemas import CreateCandidateRequest, UpdateCandidateRequest
from .models import (
    CREATE_CANDIDATE_TABLE,
    generate_candidate_id,
    INSERT_CANDIDATE_QUERY,
    GET_CANDIDATE_BY_ID_QUERY,
    GET_CANDIDATES_QUERY,
    GET_CANDIDATES_COUNT_QUERY,
    COUNT_CANDIDATES_QUERY,
    GET_CANDIDATE_BY_EMAIL_QUERY,
    GET_CANDIDATE_BY_USER_ID_QUERY,
    UPDATE_CANDIDATE_QUERY,
    DELETE_CANDIDATE_QUERY,
    UPLOAD_RESUME_QUERY,
    UPDATE_USER_PROFILE_COMPLETE_QUERY,
    DELETE_RESUME_QUERY,
    build_candidate_filters,
    GET_CANDIDATE_RESUME_QUERY,
    SOFT_DELETE,
    INSERT_CANDIDATE_RESUME_QUERY,
    GET_RESUMES_BY_CANDIDATE_QUERY,
    GET_PRIMARY_RESUME_QUERY,
    GET_RESUME_BY_ID_QUERY,
    SET_PRIMARY_RESUME_QUERY_OFF,
    SET_PRIMARY_RESUME_QUERY_ON,
    DELETE_CANDIDATE_RESUME_QUERY,
    COUNT_RESUMES_BY_CANDIDATE_QUERY,
    RESUME_USED_IN_APPLICATION_QUERY,
    GET_RESUME_EXTRACTED_DATA_QUERY,
    ADD_EXTRACTED_DATA_COLUMN,
    ADD_SHARE_RESUME_URL_COLUMN,
    MIGRATE_EXPECTED_SALARY_TO_VARCHAR,
    UPDATE_CANDIDATE_RESUME_METADATA_QUERY,
)


logger = Logger(name="CandidatesCRUD", level="INFO")


def normalize_optional(value):
    """Convert empty string to None for optional fields. Accepts null and non-empty strings as-is."""
    if isinstance(value, str) and value.strip() == "":
        return None
    return value


def _absolute_resume_url_for_fetch(resume_url: str) -> str:
    if resume_url.startswith("http"):
        return resume_url
    base = settings.resume_fetch_base_url
    return base + (resume_url if resume_url.startswith("/") else "/" + resume_url)


def _parse_get_candidate_resume_route(resume_url: str) -> Optional[tuple[str, Optional[str]]]:
    """
    If URL targets our GET /candidates/get-candidate-resume/{user_id}?resume_id=... route,
    return (user_id, resume_id or None). Otherwise None (use HTTP fetch).
    """
    u = (resume_url or "").strip()
    if u.startswith("http"):
        parsed = urlparse(u)
        path, query = parsed.path or "", parsed.query
    else:
        if "?" in u:
            path, query = u.split("?", 1)
        else:
            path, query = u, ""
    prefix = "/candidates/get-candidate-resume/"
    if not path.startswith(prefix):
        return None
    rest = path[len(prefix) :].strip("/")
    if not rest:
        return None
    user_id = rest.split("/")[0]
    qs = parse_qs(query)
    raw_rid = (qs.get("resume_id") or [None])[0]
    resume_id = None
    if raw_rid:
        resume_id = raw_rid.strip().strip('"').strip("'") or None
    return (user_id, resume_id)


async def _resolve_resume_name_for_row(
    resume_url: str, resume_file_name_opt: Optional[str]
) -> str:
    """
    mh_candidate_resumes.name: PC filename only — create payload resume_file_name, or DB name
    from upload (file.filename saved in upload_resume). No URL guessing, no S3 metadata reads.
    Falls back to "resume.pdf" so the name column is never NULL.
    """
    if resume_file_name_opt:
        return resume_file_name_opt[:255]
    parsed = _parse_get_candidate_resume_route(resume_url)
    if not parsed:
        return "resume.pdf"
    _, resume_id = parsed
    if not resume_id:
        return "resume.pdf"
    row = await async_execute_db_action(
        "SELECT name FROM mh_candidate_resumes WHERE id = %s",
        (resume_id,),
        fetchone=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    if row.success and row.data:
        n = (row.data.get("name") or "").strip()
        if n:
            return n[:255]
    return "resume.pdf"


def _extracted_data_to_jsonable(raw: Any) -> Optional[Dict[str, Any]]:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return raw
    if hasattr(raw, "model_dump"):
        return raw.model_dump()
    if hasattr(raw, "dict"):
        return raw.dict()
    return None


async def _fetch_resume_bytes(absolute_url: str) -> tuple[Optional[bytes], Optional[str]]:
    try:
        async with httpx.AsyncClient(verify=True, timeout=60.0) as client:
            resp = await client.get(absolute_url)
        if resp.status_code != 200:
            return None, (
                f"Resume download failed (HTTP {resp.status_code}) for {absolute_url}. "
                "Set RESUME_FETCH_BASE_URL to your API origin if using a relative resume path, "
                "or pass resume_extracted_data to skip downloading."
            )
        data = resp.content
        if not data:
            return None, "Resume download returned an empty file."
        if not data.startswith(b"%PDF"):
            return None, "Resume must be a PDF for extraction."
        return data, None
    except Exception as e:
        logger.error(f"Resume fetch error for URL: {e}")
        return None, f"Could not download resume: {e}"


async def _fetch_resume_pdf_for_extraction(resume_url: str) -> tuple[Optional[bytes], Optional[str]]:
    """
    Load PDF bytes for AI extraction: same-origin resume links are read from S3 (no HTTP self-call);
    other URLs use HTTP GET.
    """
    parsed = _parse_get_candidate_resume_route(resume_url)
    if parsed:
        user_id, resume_id = parsed
        try:
            file_object = await s3_upload_service.get_file_object(
                user_id, resume_id, ".pdf"
            )
            body = file_object.get("Body")
            if body is None:
                return None, "Resume file not found in storage."
            data = await asyncio.to_thread(body.read)
            if not data:
                return None, "Resume download returned an empty file."
            if not data.startswith(b"%PDF"):
                return None, "Resume must be a PDF for extraction."
            return data, None
        except HTTPException as e:
            detail = e.detail
            if isinstance(detail, str):
                return None, detail
            return None, str(detail) if detail else "Could not load resume from storage."
        except Exception as e:
            logger.error(f"Resume S3 load error: {e}")
            return None, f"Could not load resume from storage: {e}"

    abs_url = _absolute_resume_url_for_fetch(resume_url)
    return await _fetch_resume_bytes(abs_url)


# =============================================================================
# TABLE INITIALIZATION
# =============================================================================

def init_tables() -> None:
    """Initialize candidates table if it doesn't exist."""
    res = execute_db_action(CREATE_CANDIDATE_TABLE, commit=True, ServiceResult=ServiceResult)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    logger.info("Candidates table verified or created successfully.")


# =============================================================================
# CREATE OPERATIONS
# =============================================================================

async def create_candidate(candidate_data: CreateCandidateRequest, user_id: str) -> ServiceResult:
    """
    Create a new candidate profile.
    
    Args:
        candidate_data: Candidate information from request
        user_id: ID of the user creating the profile
        
    Returns:
        ServiceResult with candidate_id on success
    """
    try:
        # Check for existing candidate with same email
        existing = await get_candidate_by_email(candidate_data.email)
        if existing.success and existing.data:
            logger.info(f"Candidate {candidate_data.email} already exists")
            return ServiceResult(
                status_code=400, 
                success=False, 
                message="Candidate already exists with this email"
            )
        
        candidate_id = generate_candidate_id()
        data = candidate_data.model_dump(exclude={"user_id"})

        resume_url = normalize_optional(data.get("resume_url"))
        resume_extracted_in_request = data.get("resume_extracted_data")
        resume_file_name_opt = normalize_optional(data.get("resume_file_name"))

        resume_name_for_row: Optional[str] = None
        extracted_json_for_row: Optional[Dict[str, Any]] = None

        if resume_url:
            if resume_extracted_in_request is not None:
                if isinstance(resume_extracted_in_request, dict):
                    extracted_json_for_row = resume_extracted_in_request
                else:
                    extracted_json_for_row = _extracted_data_to_jsonable(resume_extracted_in_request)
                resume_name_for_row = await _resolve_resume_name_for_row(
                    resume_url, resume_file_name_opt
                )
            else:
                doc_bytes, fetch_err = await _fetch_resume_pdf_for_extraction(resume_url)
                if fetch_err:
                    return ServiceResult(status_code=400, success=False, message=fetch_err)
                resume_name_for_row = await _resolve_resume_name_for_row(
                    resume_url, resume_file_name_opt
                )
                extracted_raw = await extract_data(doc_bytes, EXTRACT_DATA_FROM_RESUME)
                extracted_json_for_row = _extracted_data_to_jsonable(extracted_raw)
                if extracted_raw is not None and extracted_json_for_row is None:
                    logger.warning(
                        "Resume extraction returned an unsupported type; storing extracted_data as null",
                        candidate_id=candidate_id,
                    )
                elif extracted_json_for_row is None:
                    logger.warning(
                        "AI resume extraction returned no data; storing extracted_data as null",
                        candidate_id=candidate_id,
                    )

        values = (
            candidate_id,
            user_id,
            data["first_name"],
            data["last_name"],
            data["email"],
            normalize_optional(data.get("phone")),
            normalize_optional(data.get("address")),
            data["current_position"],
            data["years_experience"],
            data.get("stack", []),
            data["skills"],
            normalize_optional(data.get("linkedin_url")),
            normalize_optional(data.get("summary")),
            normalize_optional(data.get("expected_salary")),
            normalize_optional(data.get("last_education")),
            data.get("joining_availability", "immediately"),
            resume_url,
            Json(data.get("metadata") or {})
        )
        
        result = await async_execute_db_action(
            INSERT_CANDIDATE_QUERY,
            values,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        
        if result.success:
            # Mark user profile as complete
            await async_execute_db_action(
                UPDATE_USER_PROFILE_COMPLETE_QUERY,
                (user_id,),
                commit=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            
            # If resume_url provided, also insert into mh_candidate_resumes as primary
            share_resume_url: Optional[str] = None
            if resume_url:
                resume_id = str(uuid.uuid4())
                share_resume_url = _build_share_resume_url(user_id, resume_id)
                resume_insert = await async_execute_db_action(
                    INSERT_CANDIDATE_RESUME_QUERY,
                    (
                        resume_id,
                        candidate_id,
                        resume_url,
                        True,
                        Json(extracted_json_for_row) if extracted_json_for_row is not None else None,
                        resume_name_for_row,
                        None,
                        share_resume_url,
                    ),
                    commit=True,
                    logger=logger,
                    ServiceResult=ServiceResult,
                )
                if not resume_insert.success:
                    logger.error(
                        f"Candidate {candidate_id} created but mh_candidate_resumes insert failed: {resume_insert.message}"
                    )
                    return ServiceResult(
                        status_code=400,
                        success=False,
                        message=resume_insert.message
                        or "Candidate was created but saving the resume record failed.",
                    )

            logger.info(f"Candidate {candidate_id} created successfully")
            response_data: Dict[str, Any] = {"candidate_id": candidate_id}
            if resume_url and share_resume_url:
                response_data["resume_id"] = resume_id
                response_data["share_resume_url"] = share_resume_url
            return ServiceResult(
                success=True,
                message="Candidate created successfully",
                data=response_data,
            )
        
        logger.error(f"Failed to create candidate: {result.message}")
        return ServiceResult(status_code=400, success=False, message=result.message)
        
    except Exception as e:
        logger.error(f"Error creating candidate: {str(e)}")
        return ServiceResult(
            status_code=400, 
            success=False, 
            message=f"Error creating candidate: {str(e)}"
        )


async def get_candidate_by_email(email: str) -> ServiceResult:
    """Retrieve candidate by email address."""
    try:
        result = await async_execute_db_action(
            GET_CANDIDATE_BY_EMAIL_QUERY,
            (email,),
            fetchone=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult
        )
        return result
    except Exception as e:
        logger.error(f"Error getting candidate by email: {str(e)}")
        return ServiceResult(
            status_code=400, 
            success=False, 
            message=f"Error getting candidate by email: {str(e)}"
        )


async def get_candidate_by_user_id(user_id: str) -> ServiceResult:
    """Retrieve candidate profile linked to mh_users.id."""
    try:
        return await async_execute_db_action(
            GET_CANDIDATE_BY_USER_ID_QUERY,
            (user_id,),
            fetchone=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult,
        )
    except Exception as e:
        logger.error(f"Error getting candidate by user_id: {str(e)}")
        return ServiceResult(
            status_code=400,
            success=False,
            message=f"Error getting candidate by user_id: {str(e)}",
        )


async def get_candidate(candidate_id: str) -> ServiceResult:
    """
    Retrieve candidate by ID.
    
    Args:
        candidate_id: Unique identifier of the candidate
        
    Returns:
        ServiceResult with candidate data on success
    """
    try:
        result = await async_execute_db_action(
            GET_CANDIDATE_BY_ID_QUERY,
            (candidate_id,),
            fetchone=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult
        )
        
        if result.success and result.data:
            logger.info(f"Candidate {candidate_id} retrieved successfully")
            return ServiceResult(
                success=True, 
                message="Candidate retrieved successfully", 
                data=result.data
            )
        
        logger.warning(f"Candidate {candidate_id} not found")
        return ServiceResult(status_code=404, success=False, message="Candidate not found")
        
    except Exception as e:
        logger.error(f"Error retrieving candidate {candidate_id}: {str(e)}")
        return ServiceResult(
            status_code=400, 
            success=False, 
            message=f"Error retrieving candidate: {str(e)}"
        )


async def get_candidates(
    search: Optional[str] = None,
    page: int = 1,
    page_size: Optional[int] = 10,
) -> ServiceResult:
    try:
        page = max(page or 1, 1)
        page_size = max(page_size or 10, 1)
        offset = (page - 1) * page_size

        # Build filters
        filter_string, params = build_candidate_filters(search)

        # Execute single query
        query = GET_CANDIDATES_QUERY.format(query_string=filter_string)
        data_result = await async_execute_db_action(
            query,
            params + [page_size, offset],
            fetchall=True,
            commit=False,
            logger=logger,
            ServiceResult=ServiceResult
        )

        if not data_result.success:
            return ServiceResult(
                status_code=400,
                success=False,
                message=data_result.message
            )

        rows = data_result.data or []
        total_candidates = rows[0]["total_count"] if rows else 0
        total_pages = (total_candidates + page_size - 1) // page_size if total_candidates else 0

        # Remove total_count from each row
        for row in rows:
            row.pop("total_count", None)

        return ServiceResult(
            success=True,
            message="Candidates retrieved successfully",
            data={
                "items": rows,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total_count": total_candidates,
                    "total_pages": total_pages,
                    "has_next": page < total_pages,
                    "has_prev": page > 1,
                }
            }
        )

    except Exception as e:
        logger.error(f"Error retrieving candidates: {str(e)}", exc_info=True)
        return ServiceResult(
            status_code=400,
            success=False,
            message=f"Error retrieving candidates: {str(e)}"
        )





# =============================================================================
# UPDATE OPERATIONS
# =============================================================================

async def update_candidate(
    candidate_id: str,
    candidate_data: UpdateCandidateRequest,
    user_id: Optional[str] = None
) -> ServiceResult:
    if user_id is None:
        return ServiceResult(success=False, message="User ID is required")

    try:
        # Only fields sent by client
        update_dict = candidate_data.model_dump(exclude_unset=True)

        # primary_resume_id is not a column on mh_candidates; handle separately
        primary_resume_id = update_dict.pop("primary_resume_id", None)

        if not update_dict and primary_resume_id is None:
            return ServiceResult(success=False, message="No fields provided for update")

        # Normalize optional string fields: convert "" to None
        optional_str_fields = {
            "phone", "address", "linkedin_url", "summary",
            "expected_salary", "last_education", "resume_url"
        }
        for field in optional_str_fields:
            if field in update_dict:
                update_dict[field] = normalize_optional(update_dict[field])

        # Convert complex fields
        if "metadata" in update_dict and isinstance(update_dict["metadata"], dict):
            update_dict["metadata"] = json.dumps(update_dict["metadata"])

        if update_dict:
            # Build dynamic SQL
            set_clause = ", ".join(f"{k} = %s" for k in update_dict.keys())
            values = list(update_dict.values())
            values.append(candidate_id)
            query = f"""
            UPDATE mh_candidates
            SET {set_clause}
            WHERE id = %s
            """
            result = await async_execute_db_action(
                query=query,
                params=tuple(values),
                commit=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            if not result.success:
                return ServiceResult(success=False, message=result.message)

        if primary_resume_id:
            set_primary_result = await set_primary_resume(user_id, primary_resume_id)
            if not set_primary_result.success:
                return set_primary_result

        logger.info(f"Candidate {candidate_id} updated by user {user_id}")
        return ServiceResult(
            success=True,
            message="Candidate updated successfully",
            data={"candidate_id": candidate_id}
        )

    except Exception as e:
        logger.error(f"Error updating candidate {candidate_id}: {str(e)}")
        return ServiceResult(
            status_code=400,
            success=False,
            message=str(e)
        )


# =============================================================================
# DELETE OPERATIONS
# =============================================================================

async def delete_candidate(candidate_id: str, user_id: str) -> ServiceResult:
    """
    Permanently delete a candidate record.
    
    Args:
        candidate_id: ID of candidate to delete
        user_id: ID of user performing deletion
        
    Returns:
        ServiceResult with success status
    """
    try:
        result = await async_execute_db_action(
            DELETE_CANDIDATE_QUERY,
            (candidate_id,),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        
        if result.success:
            logger.info(f"Candidate {candidate_id} deleted successfully")
            return ServiceResult(
                status_code=200, 
                success=True, 
                message="Candidate deleted successfully"
            )
        
        logger.error(f"Failed to delete candidate {candidate_id}: {result.message}")
        return ServiceResult(status_code=400, success=False, message=result.message)
        
    except Exception as e:
        logger.error(f"Error deleting candidate {candidate_id}: {str(e)}")
        return ServiceResult(
            status_code=500, 
            success=False, 
            message=f"Error deleting candidate: {str(e)}"
        )


async def soft_delete_candidate(candidate_id: str, user_id: str) -> ServiceResult:
    """

    """
    try:
        res = await async_execute_db_action(
            SOFT_DELETE,
            (candidate_id,),
            commit=True,
            ServiceResult=ServiceResult
        )

        if not res.success:
            return ServiceResult(
                success=False,
                message="Candidate not found or already deleted"
            )

        return ServiceResult(
            success=True,
            message="Candidate deleted successfully"
        )

    except Exception as e:
        logger.error(f"Error soft deleting candidate: {e}")
        return ServiceResult(success=False, message="Delete failed")


# =============================================================================
# FILE OPERATIONS (Resume & Profile Image)
# =============================================================================

async def list_resumes(user_id: str) -> ServiceResult:
    """
    List all resumes for the candidate (by user_id). Returns list of id, resume_url, is_primary, created_at.
    """
    try:
        cand = await async_execute_db_action(
            "SELECT id FROM mh_candidates WHERE user_id = %s",
            (user_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not cand.success or not cand.data:
            return ServiceResult(success=False, message="Candidate not found")
        candidate_id = cand.data["id"]
        result = await async_execute_db_action(
            GET_RESUMES_BY_CANDIDATE_QUERY,
            (candidate_id,),
            fetchall=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not result.success:
            return ServiceResult(success=False, message=result.message or "Failed to list resumes")
        rows = result.data or []
        base = (settings.BACKEND_URL or "http://localhost:8000").rstrip("/")
        data = [
            {
                "id": str(r["id"]),
                "candidate_id": str(r["candidate_id"]),
                "resume_url": base + r["resume_url"] if (r["resume_url"] or "").startswith("/") else (r["resume_url"] or ""),
                "is_primary": r["is_primary"],
                "name": r.get("name"),
                "target_job_title": r.get("target_job_title"),
                "share_resume_url": r.get("share_resume_url"),
                "created_at": r["created_at"].isoformat() if r.get("created_at") else None,
            }
            for r in rows
        ]
        return ServiceResult(success=True, message="Success", data=data)
    except Exception as e:
        logger.error(f"Error listing resumes for user {user_id}: {str(e)}")
        return ServiceResult(success=False, message=str(e), data=None)


async def upload_resume(file: UploadFile, user_id: str, extracted_data: dict = None) -> ServiceResult:
    """
    Upload a new resume: insert into mh_candidate_resumes and S3 with per-resume key.
    First resume for candidate is set as primary.
    Optionally stores extracted_data if provided.
    """
    try:
        cand = await async_execute_db_action(
            "SELECT id FROM mh_candidates WHERE user_id = %s",
            (user_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not cand.success or not cand.data:
            return ServiceResult(success=False, message="Candidate not found")
        candidate_id = str(cand.data["id"])

        # Enforce max 5 resumes per candidate
        count_res = await async_execute_db_action(
            COUNT_RESUMES_BY_CANDIDATE_QUERY,
            (candidate_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        cnt = (count_res.data or {}) if count_res.success else {}
        current_count = cnt.get("count", list(cnt.values())[0] if cnt else 0)
        if current_count >= 5:
            return ServiceResult(
                status_code=400,
                success=False,
                message=ErrorMessage.RESUME_UPLOAD_LIMIT_REACHED,
            )

        resume_id = str(uuid.uuid4())
        resume_url = await s3_upload_service.upload_resume(file, user_id, resume_id)
        if not resume_url:
            return ServiceResult(status_code=400, success=False, message="Failed to upload resume to storage")

        count_res = await async_execute_db_action(
            COUNT_RESUMES_BY_CANDIDATE_QUERY,
            (candidate_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        cnt = (count_res.data or {}) if count_res.success else {}
        count = cnt.get("count", list(cnt.values())[0] if cnt else 0)
        is_primary = count == 0
        resume_name = (file.filename or "").strip() or "resume.pdf"

        link = f"/candidates/get-candidate-resume/{user_id}?resume_id={resume_id}"
        share_resume_url = _build_share_resume_url(user_id, resume_id)
        result = await async_execute_db_action(
            INSERT_CANDIDATE_RESUME_QUERY,
            (
                resume_id,
                candidate_id,
                link,
                is_primary,
                Json(extracted_data) if extracted_data else None,
                resume_name,
                None,
                share_resume_url,
            ),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not result.success:
            logger.error(f"Failed to insert resume for user {user_id}: {result.message}")
            return ServiceResult(status_code=400, success=False, message="Resume upload failed")

        logger.info(f"Resume uploaded successfully for user {user_id}, resume_id={resume_id}")
        base = (settings.BACKEND_URL or "http://localhost:8000").rstrip("/")
        full_resume_url = base + link if link.startswith("/") else link
        return ServiceResult(
            success=True,
            message="Resume uploaded successfully",
            data={
                "id": resume_id,
                "resume_url": full_resume_url,
                "share_resume_url": share_resume_url,
                "is_primary": is_primary,
                "name": resume_name,
                "target_job_title": None,
            }
        )
    except Exception as e:
        logger.error(f"Error uploading resume for user {user_id}: {str(e)}")
        return ServiceResult(status_code=400, success=False, message=str(e))


async def delete_resume(user_id: str, resume_id: Optional[str] = None) -> ServiceResult:
    """
    Soft delete a resume while preserving DB/S3 records for application history.

    Applications keep their candidate_resume_id reference, so linked resumes remain
    available from application detail even after they are hidden from candidate lists.
    """
    try:
        cand = await async_execute_db_action(
            "SELECT id FROM mh_candidates WHERE user_id = %s",
            (user_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not cand.success or not cand.data:
            return ServiceResult(success=False, message="Candidate not found")
        candidate_id = str(cand.data["id"])

        was_primary = False
        if resume_id:
            row = await async_execute_db_action(
                """
                SELECT id, is_primary, is_deleted
                FROM mh_candidate_resumes
                WHERE id = %s AND candidate_id = %s
                """,
                (resume_id, candidate_id),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            if not row.success or not row.data:
                return ServiceResult(status_code=404, success=False, message="Resume not found")
            if row.data.get("is_deleted"):
                return ServiceResult(success=True, message="Resume already deleted")
            rid = resume_id
            was_primary = row.data.get("is_primary", False)
        else:
            primary = await async_execute_db_action(
                GET_PRIMARY_RESUME_QUERY,
                (candidate_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            if not primary.success or not primary.data:
                return ServiceResult(status_code=404, success=False, message="No resume to delete")
            rid = str(primary.data["id"])
            was_primary = True

        result = await async_execute_db_action(
            DELETE_CANDIDATE_RESUME_QUERY,
            (rid, candidate_id),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        
        if not result.success:
            return ServiceResult(status_code=400, success=False, message=result.message or "Delete failed")

        if was_primary:
            next_resume = await async_execute_db_action(
                """
                SELECT id FROM mh_candidate_resumes
                WHERE candidate_id = %s AND is_deleted = FALSE
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (candidate_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            
            if next_resume.success and next_resume.data:
                next_resume_id = str(next_resume.data["id"])
                await async_execute_db_action(
                    SET_PRIMARY_RESUME_QUERY_ON,
                    (next_resume_id, candidate_id),
                    commit=True,
                    logger=logger,
                    ServiceResult=ServiceResult
                )
                logger.info(f"Promoted resume {next_resume_id} to primary after soft deleting {rid}")

        logger.info(f"Resume soft deleted for user {user_id}, resume_id={rid}")
        return ServiceResult(success=True, message="Resume deleted successfully")
        
    except Exception as e:
        logger.error(f"Error deleting resume for user {user_id}: {str(e)}")
        return ServiceResult(status_code=400, success=False, message=str(e))


async def set_primary_resume(user_id: str, resume_id: str) -> ServiceResult:
    """Set the given resume as primary for the candidate. Only one primary per candidate."""
    try:
        cand = await async_execute_db_action(
            "SELECT id FROM mh_candidates WHERE user_id = %s",
            (user_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not cand.success or not cand.data:
            return ServiceResult(success=False, message="Candidate not found")
        candidate_id = str(cand.data["id"])

        row = await async_execute_db_action(
            GET_RESUME_BY_ID_QUERY,
            (resume_id, candidate_id),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        if not row.success or not row.data:
            return ServiceResult(status_code=404, success=False, message="Resume not found")

        await async_execute_db_action(
            SET_PRIMARY_RESUME_QUERY_OFF,
            (candidate_id,),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        await async_execute_db_action(
            SET_PRIMARY_RESUME_QUERY_ON,
            (resume_id, candidate_id),
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        logger.info(f"Primary resume set for user {user_id}, resume_id={resume_id}")
        return ServiceResult(success=True, message="Primary resume updated")
    except Exception as e:
        logger.error(f"Error setting primary resume for user {user_id}: {str(e)}")
        return ServiceResult(status_code=400, success=False, message=str(e))


async def get_file_object(user_id: str, resume_id: Optional[str] = None):
    """
    Retrieve resume file from S3. If resume_id provided, serves that file; else primary resume or legacy key.
    """
    try:
        file_extension = ".pdf"
        if resume_id:
            sid = resume_id
        else:
            cand = await async_execute_db_action(
                "SELECT id FROM mh_candidates WHERE user_id = %s",
                (user_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            if not cand.success or not cand.data:
                raise NotFoundError(ErrorMessage.RESOURCE_NOT_FOUND)
            candidate_id = str(cand.data["id"])
            primary = await async_execute_db_action(
                GET_PRIMARY_RESUME_QUERY,
                (candidate_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult
            )
            if primary.success and primary.data:
                sid = str(primary.data["id"])
            else:
                sid = None
        file_object = await s3_upload_service.get_file_object(user_id, sid, file_extension)
        body = file_object.get("Body")
        if body is None:
            raise NotFoundError(ErrorMessage.RESOURCE_NOT_FOUND)
        pdf_bytes = await asyncio.to_thread(body.read)
        filename = f"{resume_id or user_id}_resume.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Type": "application/pdf",
                "Content-Disposition": f'inline; filename="{filename}"',
                "Content-Length": str(len(pdf_bytes))
            }
        )
    except HTTPException:
        raise
    except Exception:
        logger.error(
            f"Error getting file object for user {user_id}",
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail=ErrorMessage.INTERNAL_ERROR)


async def upload_profile_image(file: UploadFile, user_id: str) -> ServiceResult:
    """
    Upload candidate profile image to S3.
    
    Args:
        file: Image file
        user_id: ID of the candidate
        
    Returns:
        ServiceResult with image URL on success
    """
    try:
        profile_image_url = await s3_upload_service.upload_profile_image(file, user_id)
        return ServiceResult(
            success=True, 
            message="Profile image uploaded successfully", 
            data={"profile_image_url": profile_image_url}
        )
    except Exception as e:
        logger.error(f"Error uploading profile image for user {user_id}: {str(e)}")
        return ServiceResult(
            status_code=400, 
            success=False, 
            message=f"Error uploading profile image: {str(e)}"
        )


async def get_profile_image_presigned_url(user_id: str):
    """
    Get pre-signed URL for profile image access.
    
    Args:
        user_id: ID of the candidate
        
    Returns:
        Pre-signed URL string
    """
    try:
        presigned_url = await s3_upload_service.get_profile_image_presigned_url(user_id)
        return presigned_url
    except Exception as e:
        logger.error(f"Error getting profile image presigned URL for user {user_id}: {str(e)}")
        return ServiceResult(
            status_code=400, 
            success=False, 
            message=f"Error getting profile image presigned URL: {str(e)}"
        )


async def delete_profile_image(user_id: str) -> ServiceResult:
    """
    Delete candidate profile image from S3.
    
    Args:
        user_id: ID of the candidate
        
    Returns:
        ServiceResult with success status
    """
    try:
        await s3_upload_service.delete_profile_image(user_id)
        return ServiceResult(success=True, message="Profile image deleted successfully")
    except Exception as e:
        logger.error(f"Error deleting profile image for user {user_id}: {str(e)}")
        return ServiceResult(
            status_code=400, 
            success=False, 
            message=f"Error deleting profile image: {str(e)}"
        )


async def get_resume_extracted_data(resume_id: str) -> ServiceResult:
    """Retrieve extracted data for a specific resume by ID."""
    try:
        result = await async_execute_db_action(
            GET_RESUME_EXTRACTED_DATA_QUERY,
            (resume_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        
        if not result.success:
            return ServiceResult(status_code=500, success=False, message="Database error")
        
        if not result.data:
            return ServiceResult(status_code=404, success=False, message="Resume not found")
        
        extracted_data = result.data.get("extracted_data")
        if not extracted_data:
            return ServiceResult(
                status_code=404,
                success=False,
                message="No extracted data available for this resume"
            )
        
        return ServiceResult(
            success=True,
            message="Extracted data retrieved successfully",
            data={
                "resume_id": str(result.data["id"]),
                "candidate_id": str(result.data["candidate_id"]),
                "user_id": str(result.data["user_id"]),
                "extracted_data": extracted_data,
                "created_at": result.data["created_at"].isoformat() if result.data.get("created_at") else None
            }
        )
    except Exception as e:
        logger.error(f"Error getting extracted data for resume {resume_id}: {str(e)}")
        return ServiceResult(status_code=500, success=False, message="Failed to retrieve extracted data")


async def ensure_extracted_data_column() -> bool:
    """Ensure the extracted_data column exists in mh_candidate_resumes table."""
    try:
        result = await async_execute_db_action(
            ADD_EXTRACTED_DATA_COLUMN,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        return result.success
    except Exception as e:
        logger.error(f"Error adding extracted_data column: {str(e)}")
        return False


async def ensure_share_resume_url_column() -> bool:
    """Ensure share_resume_url exists on mh_candidate_resumes (public resume-secure link)."""
    try:
        result = await async_execute_db_action(
            ADD_SHARE_RESUME_URL_COLUMN,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )
        return result.success
    except Exception as e:
        logger.error(f"Error adding share_resume_url column: {str(e)}")
        return False


async def migrate_expected_salary_to_varchar() -> bool:
    """Migrate expected_salary column from NUMERIC to VARCHAR if needed."""
    try:
        result = await async_execute_db_action(
            MIGRATE_EXPECTED_SALARY_TO_VARCHAR,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult
        )
        return result.success
    except Exception as e:
        logger.info(f"expected_salary migration skipped (already VARCHAR or no change needed): {str(e)}")
        return True


async def update_resume_metadata(
    resume_id: str,
    user_id: str,
    name: Optional[str] = None,
    target_job_title: Optional[str] = None,
    can_view_all: bool = False,
) -> ServiceResult:
    """
    Update name and/or target_job_title for a specific resume.

    Access Control:
    - Candidate (can_view_all=False): can only update their own resume.
    - HR/Admin (can_view_all=True): can update any resume.
    """
    try:
        # normalize: empty string treated as None
        if isinstance(name, str) and name.strip() == "":
            name = None
        if isinstance(target_job_title, str) and target_job_title.strip() == "":
            target_job_title = None

        if name is None and target_job_title is None:
            return ServiceResult(
                status_code=400,
                success=False,
                message="No fields provided for update. Provide name and/or target_job_title.",
            )

        if can_view_all:
            # HR/Admin: just verify resume exists (no candidate ownership check)
            row = await async_execute_db_action(
                """
                SELECT id, candidate_id
                FROM mh_candidate_resumes
                WHERE id = %s
                """,
                (resume_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )
            if not row.success or not row.data:
                return ServiceResult(status_code=404, success=False, message="Resume not found")
        else:
            # Candidate: verify they own the resume
            cand = await async_execute_db_action(
                "SELECT id FROM mh_candidates WHERE user_id = %s",
                (user_id,),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )
            if not cand.success or not cand.data:
                return ServiceResult(status_code=404, success=False, message="Candidate not found")

            candidate_id = str(cand.data["id"])
            row = await async_execute_db_action(
                GET_RESUME_BY_ID_QUERY,
                (resume_id, candidate_id),
                fetchone=True,
                logger=logger,
                ServiceResult=ServiceResult,
            )
            if not row.success or not row.data:
                return ServiceResult(status_code=404, success=False, message="Resume not found")

        result = await async_execute_db_action(
            UPDATE_CANDIDATE_RESUME_METADATA_QUERY,
            (name, target_job_title, resume_id),
            fetchone=True,
            commit=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        if not result.success or not result.data:
            return ServiceResult(status_code=400, success=False, message="Failed to update resume metadata")

        logger.info(f"Resume metadata updated: resume_id={resume_id}, user_id={user_id}")
        return ServiceResult(
            success=True,
            message="Resume metadata updated successfully",
            data=dict(result.data),
        )

    except Exception as e:
        logger.error(f"Error updating resume metadata {resume_id}: {str(e)}")
        return ServiceResult(status_code=500, success=False, message="Failed to update resume metadata")
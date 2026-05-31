"""Resume CRUD: AI comparison, secure viewer PDF streaming, and resume deletion (DB + S3)."""
from __future__ import annotations

import asyncio
from typing import Optional

import httpx
from fastapi import HTTPException
from fastapi.responses import Response

from core.responses import ErrorMessage, NotFoundError
from core.schemas import ServiceResult
from db.postgresql import async_execute_db_action
from dependencies.logger import Logger
from modules.ai_automation.extract_data import compare_resume_with_jd_gemini
from modules.candidate.models import (
    GET_PRIMARY_RESUME_QUERY,
    GET_RESUME_BY_ID_QUERY,
    GET_RESUME_EXTRACTED_DATA_QUERY,
    UPDATE_CANDIDATE_RESUME_METADATA_QUERY,
)
from modules.jobs.crud import get_job
from modules.resume.prompts import COMPARE_RESUME_WITH_JOB_DESCRIPTION
from modules.utils.s3_upload import s3_upload_service

logger = Logger(name="ResumeCRUD", level="INFO")


async def compare_resume_with_jd(resume_url: str, job_id: str) -> ServiceResult:
    """Compare candidate resume with job description via AI. Returns ServiceResult with score, match_level, skills, recommendation."""
    try:
        if not resume_url or not str(resume_url).strip():
            logger.warning("compare_resume_with_jd missing or empty resume_url", job_id=job_id)
            return ServiceResult(success=False, message="Resume URL is required")

        resume_url = str(resume_url).strip()
        logger.info("compare_resume_with_jd started", job_id=job_id, resume_url_length=len(resume_url))

        job_data = await get_job(job_id)
        if not job_data.success or not job_data.data:
            logger.warning("compare_resume_with_jd job not found", job_id=job_id)
            return ServiceResult(success=False, message=f"Job with ID {job_id} not found")

        job_description = job_data.data["description"]
        job_title = job_data.data["title"]
        logger.debug("compare_resume_with_jd job fetched", job_id=job_id, job_title=(job_title[:80] if job_title else ""))

        async with httpx.AsyncClient(verify=True, timeout=30.0) as http_client:
            http_response = await http_client.get(resume_url)
            doc_data = http_response.content

        if http_response.status_code != 200:
            logger.warning(
                "compare_resume_with_jd resume URL returned non-200",
                job_id=job_id,
                status=http_response.status_code,
                resume_bytes=len(doc_data or b""),
            )
            return ServiceResult(
                success=False,
                message=(
                    f"Resume download failed (HTTP {http_response.status_code}). "
                    "Check S3 credentials/bucket or RESUME_FETCH_BASE_URL (local dev uses deployed API by default)."
                ),
            )

        if not doc_data or not doc_data.startswith(b"%PDF"):
            logger.warning(
                "compare_resume_with_jd response is not a PDF",
                job_id=job_id,
                resume_bytes=len(doc_data or b""),
                preview=(doc_data[:120] if doc_data else b""),
            )
            return ServiceResult(
                success=False,
                message=(
                    f"Resume response is not a PDF ({len(doc_data or b'')} bytes). "
                    "Confirm the resume URL returns a valid file."
                ),
            )

        logger.info("compare_resume_with_jd resume fetched", job_id=job_id, resume_bytes=len(doc_data))

        prompt = COMPARE_RESUME_WITH_JOB_DESCRIPTION.format(
            job_title=job_title,
            job_description=job_description
        )

        raw = await compare_resume_with_jd_gemini(doc_data, prompt)
        if raw is None:
            logger.warning(
                "compare_resume_with_jd AI returned no data",
                job_id=job_id,
                reason="AI response was None",
            )
            return ServiceResult(success=False, message="Resume comparison failed: no result from AI")

        # Normalize to dict (AI may return dict or Pydantic/object)
        if isinstance(raw, dict):
            comparison_result = dict(raw)
        elif hasattr(raw, "model_dump"):
            comparison_result = raw.model_dump()
        elif hasattr(raw, "keys"):
            comparison_result = dict(raw)
        else:
            comparison_result = getattr(raw, "__dict__", None) or {}
        if not isinstance(comparison_result, dict):
            comparison_result = {}

        # --- Normalize score: AI may return int, float, None, or under different key ---
        score_raw = comparison_result.get("score") if comparison_result.get("score") is not None else comparison_result.get("total_score_pct")
        if score_raw is not None:
            try:
                score = max(0, min(100, int(float(score_raw))))
            except (TypeError, ValueError):
                logger.warning(
                    "compare_resume_with_jd score normalization failed, using 0",
                    job_id=job_id,
                    score_raw=str(score_raw)[:50],
                )
                score = 0
        else:
            # Log what keys AI returned so we can fix mapping if score is under a different name
            ai_keys = list(comparison_result.keys()) if isinstance(comparison_result, dict) else []
            logger.info(
                "compare_resume_with_jd no score in AI response (score/total_score_pct missing), using 0",
                job_id=job_id,
                ai_response_keys=ai_keys,
            )
            score = 0

        comparison_result["score"] = score

        if score == 0:
            ai_keys = [k for k in (comparison_result.keys() if isinstance(comparison_result, dict) else [])]
            logger.info(
                "compare_resume_with_jd success but score=0 (check if AI uses a different score key)",
                job_id=job_id,
                score_raw=score_raw,
                ai_response_keys=ai_keys,
            )

        # --- Add score-based classification ---
        if score >= 90:
            match_level = "Strong Match"
        elif score >= 80:
            match_level = "Good Match"
        elif score >= 50:
            match_level = "Potential Match"
        else:
            match_level = "Weak Match"

        comparison_result["match_level"] = match_level
        comparison_result.setdefault("matching_skills", [])
        comparison_result.setdefault("missing_skills", [])
        comparison_result.setdefault("recommendation", None)

        logger.info(
            "compare_resume_with_jd success",
            job_id=job_id,
            score=score,
            match_level=match_level,
        )
        return ServiceResult(
            success=True,
            message=f"Resume compared successfully — {match_level}",
            data=comparison_result
        )

    except Exception as e:
        logger.error(
            "compare_resume_with_jd error",
            job_id=job_id,
            error=str(e),
            error_type=type(e).__name__,
            exc_info=True,
        )
        return ServiceResult(success=False, message=f"Error comparing resume with job description: {str(e)}")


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
                ServiceResult=ServiceResult,
            )
            if cand.success and cand.data:
                candidate_id = str(cand.data["id"])
                primary = await async_execute_db_action(
                    GET_PRIMARY_RESUME_QUERY,
                    (candidate_id,),
                    fetchone=True,
                    logger=logger,
                    ServiceResult=ServiceResult,
                )
                if primary.success and primary.data:
                    sid = str(primary.data["id"])
                else:
                    sid = None
            else:
                # No candidate row (e.g. user created without profile yet): serve legacy S3 key only.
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
                "Content-Length": str(len(pdf_bytes)),
            },
        )
    except HTTPException:
        raise
    except Exception:
        logger.error(
            f"Error getting file object for user {user_id}",
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail=ErrorMessage.INTERNAL_ERROR)


async def delete_resume(user_id: str, resume_id: Optional[str] = None) -> ServiceResult:
    """
    Soft delete a resume using the canonical candidate resume deletion flow.
    """
    from modules.candidate.crud import delete_resume as delete_candidate_resume

    return await delete_candidate_resume(user_id, resume_id)


async def get_resume_extracted_data(resume_id: str) -> ServiceResult:
    """Retrieve extracted data for a specific resume by ID."""
    try:
        result = await async_execute_db_action(
            GET_RESUME_EXTRACTED_DATA_QUERY,
            (resume_id,),
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult,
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
                message="No extracted data available for this resume",
            )

        return ServiceResult(
            success=True,
            message="Extracted data retrieved successfully",
            data={
                "resume_id": str(result.data["id"]),
                "candidate_id": str(result.data["candidate_id"]),
                "user_id": str(result.data["user_id"]),
                "extracted_data": extracted_data,
                "created_at": result.data["created_at"].isoformat() if result.data.get("created_at") else None,
            },
        )
    except Exception as e:
        logger.error(f"Error getting extracted data for resume {resume_id}: {str(e)}")
        return ServiceResult(status_code=500, success=False, message="Failed to retrieve extracted data")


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

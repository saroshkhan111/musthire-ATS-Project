from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse

from core.config import settings
from core.deps import get_db
from core.responses import ErrorMessage, NotFoundError, ValidationError, AuthenticationError
from core.schemas import ServiceResult
from db.postgresql import execute_db_action
from modules.auth.dependencies import get_current_user
from modules.utils.email_token import (
    create_email_verification_token,
    verify_email_verification_token,
)

from .crud import (
    create_ai_interview_answer,
    delete_ai_interview_questions,
    get_interview_scores,
    get_random_ai_interview_questions,
    update_ai_interview_questions,
)
from .models import CHECK_AI_INTERVIEW_FLAG_SQL, SET_AI_INTERVIEW_FLAG_SQL
from .schema import CreateAiInterviewQuestionRequest, UpdateAiInterviewQuestionRequest

router = APIRouter(prefix="/ai-interview", tags=["ai_interview"])


def _frontend_base_url() -> str:
    return settings.FRONTEND_URLS[0].rstrip("/")


@router.put("/{application_id}", response_model=ServiceResult)
async def update_ai_interview_questions_route(
    application_id: UUID,
    request: UpdateAiInterviewQuestionRequest,
    current_user: dict = Depends(get_current_user),
):
    result = await update_ai_interview_questions(application_id, request)
    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)
    return result


@router.delete("/{application_id}", response_model=ServiceResult)
async def delete_ai_interview_questions_route(
    application_id: UUID,
    current_user: dict = Depends(get_current_user),
):
    result = await delete_ai_interview_questions(application_id)
    if not result.success:
        raise NotFoundError(ErrorMessage.RESOURCE_NOT_FOUND)
    return result


@router.get("/{job_id}/random-questions", response_model=ServiceResult)
async def random_questions(
    job_id: str,
    interview_id: str,
    current_user: dict = Depends(get_current_user),
):
    try:
        UUID(interview_id)
        UUID(job_id)
    except (ValueError, AttributeError):
        raise ValidationError("Invalid interview ID or job ID format")

    result = execute_db_action(
        CHECK_AI_INTERVIEW_FLAG_SQL,
        {"interview_id": interview_id},
        ServiceResult=ServiceResult,
        fetchone=True,
    )
    if not result.success or result.data is None:
        raise NotFoundError(ErrorMessage.INTERVIEW_NOT_FOUND)

    ai_interview_enabled = bool(result.data and result.data.get("ai_interview"))

    if current_user["user_type"] == "candidate":
        if not ai_interview_enabled:
            raise HTTPException(status_code=403, detail=ErrorMessage.AI_INTERVIEW_NOT_ENABLED)
        questions = await get_random_ai_interview_questions(job_id)
        if not questions or not questions.success or not questions.data:
            raise NotFoundError(
                questions.message if questions and questions.message else ErrorMessage.AI_INTERVIEW_QUESTIONS_NOT_FOUND
            )
        return questions

    permissions = current_user.get("permissions", [])
    if "jobs_view_all" not in permissions and "interviews_view_all" not in permissions:
        raise HTTPException(status_code=403, detail=ErrorMessage.AI_INTERVIEW_QUESTIONS_ACCESS_DENIED)

    questions = await get_random_ai_interview_questions(job_id)
    if not questions or not questions.success or not questions.data:
        raise NotFoundError(
            questions.message if questions and questions.message else ErrorMessage.AI_INTERVIEW_QUESTIONS_NOT_FOUND
        )
    return questions


@router.post("/submit_answer")
async def submit_audio_answer(
    application_id: str = Form(...),
    interview_id: str = Form(...),
    question: str = Form(...),
    difficulty: str = Form(...),
    audio_file: UploadFile = None,
):
    if not audio_file:
        raise ValidationError(ErrorMessage.MISSING_REQUIRED_FIELD)
    audio_bytes = await audio_file.read()
    return await create_ai_interview_answer(
        application_id=application_id,
        interview_id=interview_id,
        question=question,
        difficulty=difficulty,
        audio_bytes=audio_bytes,
    )


@router.get("/scores/{application_id}/{interview_id}", response_model=ServiceResult)
async def get_interview_scores_endpoint(
    application_id: UUID,
    interview_id: UUID,
    current_user: dict = Depends(get_current_user),
):
    result = await get_interview_scores(str(application_id), str(interview_id))
    if not result.success:
        raise NotFoundError(ErrorMessage.RESOURCE_NOT_FOUND)
    return result


@router.get("/answer-audio/{application_id}/{interview_id}/{audio_id}.mp3")
async def answer_audio(application_id: str, interview_id: str, audio_id: str):
    from modules.utils.s3_upload import S3UploadService
    import asyncio

    s3_service = S3UploadService()
    key = f"audio_answers/{application_id}/{interview_id}/{audio_id}.mp3"

    try:
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: s3_service.s3_client.get_object(Bucket=s3_service.bucket_name, Key=key),
        )

        def generate():
            for chunk in iter(lambda: response["Body"].read(1024 * 32), b""):
                yield chunk

        return StreamingResponse(
            generate(),
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": "inline; filename=answer.mp3",
                "Accept-Ranges": "bytes",
            },
        )
    except Exception as e:
        if "NoSuchKey" in str(e) or "404" in str(e):
            raise NotFoundError(ErrorMessage.RESOURCE_NOT_FOUND)
        raise HTTPException(status_code=500, detail=ErrorMessage.INTERNAL_ERROR)


@router.get("/ai-interview-link", response_model=ServiceResult)
async def generate_ai_interview_temp_link(
    application_id: str,
    interview_id: str,
    job_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Temporary candidate interview link → frontend login with application context."""
    backend_url = (settings.BACKEND_URL or "").rstrip("/")
    redirect_with_ids = (
        f"{_frontend_base_url()}/login"
        f"?application_id={application_id}"
        f"&interview_id={interview_id}"
        f"&job_id={job_id}"
    )
    token = create_email_verification_token(
        data={
            "type": "ai_interview_link",
            "application_id": application_id,
            "interview_id": interview_id,
            "job_id": job_id,
        },
        redirect_url=redirect_with_ids,
        expires_delta=timedelta(minutes=15),
    )
    return ServiceResult(
        success=True,
        message="Temporary interview link generated",
        data={"url": f"{backend_url}/ai-interview/interview-redirect?token={token}"},
    )


@router.get("/interview-redirect")
async def ai_interview_redirect(token: str):
    payload = verify_email_verification_token(token)
    if not payload or payload.get("type") != "ai_interview_link":
        raise AuthenticationError(ErrorMessage.TOKEN_INVALID)
    redirect_url = payload.get("redirect_url") or f"{_frontend_base_url()}/login"
    return RedirectResponse(url=redirect_url, status_code=302)


@router.post("/mark-ai-interview", response_model=ServiceResult)
async def mark_ai_interview_flag(
    application_id: str,
    interview_id: str,
    is_ai_interview: bool = True,
    db=Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    try:
        row = db.fetch_one(
            SET_AI_INTERVIEW_FLAG_SQL,
            {
                "application_id": application_id,
                "interview_id": interview_id,
                "is_ai_interview": is_ai_interview,
            },
        )
        if not row:
            raise NotFoundError(ErrorMessage.INTERVIEW_NOT_FOUND)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail=ErrorMessage.INTERNAL_ERROR)

    return ServiceResult(
        success=True,
        message="Interview AI flag updated successfully",
        data={
            "interview_id": row["id"],
            "ai_interview": row.get("ai_interview"),
        }
        if isinstance(row, dict)
        else None,
    )

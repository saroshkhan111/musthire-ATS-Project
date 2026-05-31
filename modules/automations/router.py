from fastapi import APIRouter, UploadFile, File, Depends
from fastapi.responses import JSONResponse
from modules.automations.output_perser import CandidateBase
from modules.auth.dependencies import get_current_user, require_roles
from typing import Any, Optional
import tempfile
import pathlib
from core.schemas import ServiceResult
from core.responses import APIResponse, ErrorMessage, handle_exception
import os
import logging

from core.config import settings, google_gemini_api_keys_from
from core.ai_provider import should_retry_gemini_with_backup_key
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/automations", tags=["Automations"])

# Role-based access: Only HR and Admin can access Automations
hr_admin_only = require_roles(["hr", "admin"])


def output_parser(response: Any) -> list[CandidateBase]:
    if not response or not isinstance(response, list):
        return []

    candidates = []
    for item in response:
        candidate = CandidateBase(**item) 
        candidates.append(candidate)

    return candidates


def process_resume_with_gemini(file_path: str) -> Any:
    file_path = pathlib.Path(file_path)
    file_bytes = file_path.read_bytes()
    prompt = "Extract information from this document"
    keys = google_gemini_api_keys_from(settings)
    if not keys:
        raise ValueError("Gemini API key not configured")

    last_err: Optional[Exception] = None
    for idx, api_key in enumerate(keys):
        client = genai.Client(api_key=api_key)
        try:
            response = client.models.generate_content(
                model=settings.GEN_AI_MODEL_NAME,
                contents=[
                    types.Part.from_bytes(
                        data=file_bytes,
                        mime_type='application/pdf',
                    ),
                    prompt
                ],
                config={'response_mime_type': 'application/json',
                'response_schema': list[CandidateBase]}
            )
            logger.debug("Resume extraction request completed")
            return response.parsed
        except Exception as e:
            last_err = e
            if idx + 1 < len(keys) and should_retry_gemini_with_backup_key(e):
                logger.warning("Gemini resume extraction failed, trying alternate API key: %s", e)
                continue
            raise

    if last_err:
        raise last_err
    raise RuntimeError("Gemini resume extraction failed")


@router.post("/upload_resume")
async def process_resume(
    user_id: int,
    file: UploadFile = File(...),
    current_user: dict = Depends(hr_admin_only)
):
    """
    Process and extract data from resume using AI.
    Only HR and Admin users can access this endpoint.
    """
    if file.content_type not in ["application/pdf", "application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "text/plain"]:
        return APIResponse.bad_request(message=ErrorMessage.INVALID_FILE_TYPE)
    try:
        tmp_dir = "/tmp/resume"
        os.makedirs(tmp_dir, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=tmp_dir, delete=False) as temp_file:
            content = await file.read()
            temp_file.write(content)
            temp_file_path = temp_file.name

        result = process_resume_with_gemini(temp_file_path)
        return APIResponse.success(data=result, message="Resume processed successfully")
    except Exception as e:
        logger.error(f"Error processing resume: {e}")
        return handle_exception(e, ErrorMessage.INTERNAL_ERROR)
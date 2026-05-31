"""
Autocreate: extract resume PDF, create candidate user (fixed password), profile, and resume row.
Does not send any email.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Dict, Optional

from fastapi import UploadFile
from pydantic import EmailStr, TypeAdapter, ValidationError
from starlette.datastructures import Headers

from core.constants import get_role_id
from core.config import settings
from core.schemas import ServiceResult
from dependencies.logger import Logger
from modules.ai_automation.extract_data import extract_data
from modules.auth import crud as auth_crud
from modules.auth.schemas.models import User
from modules.candidate import crud as candidate_crud
from modules.candidate.schemas import CandidateJoiningAvailability, CreateCandidateRequest
from modules.resume.prompts import EXTRACT_DATA_FROM_RESUME
from modules.utils.password import hash_password
from modules.utils.s3_upload import s3_upload_service

from .schema import AutocreateFromPdfResponseData, AutocreateUserResumeResponseData

logger = Logger(name="Autocreate", level="INFO")
# Also log to root so messages always appear in uvicorn/console output.
_log = logging.getLogger(__name__)

AUTOCREATE_PASSWORD = "ABC@1234"

# mh_users.email is VARCHAR(50)
MAX_USER_EMAIL_LEN = 50

_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)


def _extraction_to_dict(raw: Any) -> Dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        return raw[0]
    if hasattr(raw, "model_dump"):
        d = raw.model_dump()
        return d if isinstance(d, dict) else {}
    if hasattr(raw, "dict"):
        d = raw.dict()
        return d if isinstance(d, dict) else {}
    try:
        from collections.abc import Mapping

        if isinstance(raw, Mapping):
            return dict(raw)
    except Exception:
        pass
    return {}


def _pick(d: Dict[str, Any], *keys: str, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def _extract_email_from_payload(extracted: Dict[str, Any]) -> Optional[str]:
    """
    Gemini may return flat keys, camelCase, or nest contact info — try several strategies.
    """
    flat_keys = (
        "email",
        "Email",
        "e_mail",
        "e-mail",
        "contact_email",
        "contactEmail",
        "work_email",
        "workEmail",
        "personal_email",
        "personalEmail",
        "mail",
    )
    for k in flat_keys:
        v = extracted.get(k)
        if v is not None and str(v).strip():
            return str(v).strip()

    for v in extracted.values():
        if isinstance(v, dict):
            for k in flat_keys:
                inner = v.get(k)
                if inner is not None and str(inner).strip():
                    return str(inner).strip()
        if isinstance(v, str) and "@" in v:
            m = _EMAIL_RE.search(v)
            if m:
                return m.group(0).strip()

    try:
        blob = json.dumps(extracted, default=str)
    except Exception:
        blob = str(extracted)
    m = _EMAIL_RE.search(blob)
    if m:
        return m.group(0).strip()

    found: list[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                lk = str(k).lower()
                if "email" in lk and isinstance(v, str) and "@" in v:
                    mm = _EMAIL_RE.search(v)
                    if mm:
                        found.append(mm.group(0).strip())
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)
        elif isinstance(obj, str) and "@" in obj:
            mm = _EMAIL_RE.search(obj)
            if mm:
                found.append(mm.group(0).strip())

    _walk(extracted)
    return found[0] if found else None


def _normalize_upload_mime(content_type: Optional[str]) -> str:
    return (content_type or "").split(";")[0].strip().lower()


def _pdf_bytes_look_valid(pdf_bytes: bytes) -> bool:
    return bool(pdf_bytes.startswith(b"%PDF"))


def _upload_file_for_s3(original: UploadFile, pdf_bytes: bytes) -> UploadFile:
    """S3 upload checks MIME strictly; force application/pdf after we validated bytes."""
    buf = BytesIO(pdf_bytes)
    return UploadFile(
        file=buf,
        size=len(pdf_bytes),
        filename=(original.filename or "resume.pdf")[:255],
        headers=Headers({"content-type": "application/pdf"}),
    )


def _parse_years_experience(val: Any) -> int:
    if val is None:
        return 0
    if isinstance(val, bool):
        return 0
    if isinstance(val, int):
        return max(0, val)
    s = str(val).strip()
    m = re.search(r"\d+", s)
    return int(m.group()) if m else 0


def _normalize_skills(val: Any) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str):
        parts = re.split(r"[,;|]", val)
        return [p.strip() for p in parts if p.strip()]
    return []


def _normalize_stack(val: Any) -> Optional[list[str]]:
    if val is None:
        return None
    if isinstance(val, list):
        out = [str(x).strip() for x in val if str(x).strip()]
        return out or None
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return None


async def _unique_username_from_email(email: str) -> str:
    local = (email.split("@", 1)[0] if "@" in email else email).strip() or "user"
    base = local[:50]
    candidate = base
    suffix = 0
    while True:
        uname = candidate[:50]
        res = await auth_crud.get_user_by_username(uname)
        if not (res.success and res.data):
            return uname
        suffix += 1
        candidate = f"{base[:40]}_{suffix}"


def _build_create_candidate_request(extracted: Dict[str, Any], email: str) -> CreateCandidateRequest:
    first = _pick(extracted, "first_name", "firstName", "first name") or "Unknown"
    last = _pick(extracted, "last_name", "lastName", "last name") or "Candidate"
    phone = _pick(extracted, "phone", "phoneNumber")
    address = _pick(extracted, "address", "location") or "Not specified"
    current_position = (
        _pick(extracted, "current_position", "currentRole", "current_role") or "Not specified"
    )
    years = _parse_years_experience(
        _pick(extracted, "years_experience", "yearsExperience", "years_of_experience")
    )
    skills = _normalize_skills(_pick(extracted, "skills"))
    if not skills:
        skills = ["Not listed"]
    stack = _normalize_stack(_pick(extracted, "stack"))
    linkedin = _pick(extracted, "linkedin_url", "linkedinUrl", "linkedin")
    summary = _pick(extracted, "summary")
    expected_salary = _pick(extracted, "expected_salary", "expectationSalary", "expectation_salary")
    last_education = _pick(extracted, "last_education", "lastEducation", "education")

    return CreateCandidateRequest(
        first_name=str(first)[:255],
        last_name=str(last)[:255],
        email=email,
        phone=phone,
        address=address,
        current_position=str(current_position)[:255],
        years_experience=years,
        stack=stack,
        skills=skills,
        linkedin_url=linkedin,
        summary=summary,
        expected_salary=expected_salary,
        last_education=last_education,
        joining_availability=CandidateJoiningAvailability.IMMEDIATELY,
        resume_url=None,
        resume_extracted_data=None,
        resume_file_name=None,
        metadata=None,
    )


async def _rollback_user_and_candidate(user_id: str, candidate_id: Optional[str]) -> None:
    if candidate_id:
        await candidate_crud.delete_candidate(candidate_id, user_id)
    await auth_crud.delete_user(user_id)


@dataclass(frozen=True)
class _AutocreateUserFromPdfContext:
    file: UploadFile
    pdf_bytes: bytes
    extracted: Dict[str, Any]
    email_str: str
    user_id: str
    username: str


async def _autocreate_user_from_pdf_file(
    file: UploadFile,
) -> tuple[Optional[ServiceResult], Optional[_AutocreateUserFromPdfContext]]:
    """
    Validate PDF, extract resume fields, create candidate user (fixed password).
    Returns (error ServiceResult, None) or (None, context).
    """
    mime = _normalize_upload_mime(file.content_type)
    fname = (file.filename or "").lower()
    pdf_mimes = (
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
        "binary/octet-stream",
    )
    if mime not in pdf_mimes and not (mime == "" and fname.endswith(".pdf")):
        return (
            ServiceResult(
                success=False,
                message=(
                    f"Expected a PDF file. content-type was {file.content_type!r} "
                    f"(normalized: {mime!r}). Use application/pdf or application/octet-stream with a .pdf file."
                ),
                status_code=400,
            ),
            None,
        )

    pdf_bytes = await file.read()
    await file.seek(0)

    if not _pdf_bytes_look_valid(pdf_bytes):
        return (
            ServiceResult(
                success=False,
                message="File does not look like a PDF (missing %PDF header).",
                status_code=400,
            ),
            None,
        )

    extracted_raw = await extract_data(pdf_bytes, EXTRACT_DATA_FROM_RESUME)
    extracted = _extraction_to_dict(extracted_raw)

    if extracted:
        keys = list(extracted.keys())
        logger.info("Autocreate AI extraction keys", keys=keys)
        _log.info("autocreate: extraction keys=%s", keys)
    else:
        logger.warning(
            "Autocreate AI extraction returned empty payload",
            raw_type=type(extracted_raw).__name__,
        )
        _log.warning("autocreate: empty extraction, raw_type=%s", type(extracted_raw).__name__)

    raw_email = _extract_email_from_payload(extracted)
    logger.info("Autocreate extracted email (raw)", raw_email=repr(raw_email))
    _log.info("autocreate: extracted_email_raw=%r", raw_email)

    if not raw_email:
        return (
            ServiceResult(
                success=False,
                message="Could not extract an email address from the resume.",
                status_code=400,
            ),
            None,
        )

    try:
        email = TypeAdapter(EmailStr).validate_python(str(raw_email).strip())
    except Exception as exc:
        logger.warning(
            "Autocreate email validation failed",
            raw_email=repr(raw_email),
            error=str(exc),
        )
        return (
            ServiceResult(
                success=False,
                message=f"Extracted email is not valid: {raw_email!r}",
                status_code=400,
            ),
            None,
        )

    email_str = str(email)
    logger.info("Autocreate normalized email", email=email_str)
    _log.info("autocreate: normalized_email=%s", email_str)

    if len(email_str) > MAX_USER_EMAIL_LEN:
        logger.warning(
            "Autocreate email exceeds mh_users.email length",
            email=email_str,
            length=len(email_str),
            max_len=MAX_USER_EMAIL_LEN,
        )
        return (
            ServiceResult(
                success=False,
                message=(
                    f"Extracted email is longer than {MAX_USER_EMAIL_LEN} characters "
                    "(database limit for user email). Shorten or fix the resume."
                ),
                status_code=400,
            ),
            None,
        )

    existing_user = await auth_crud.get_user_by_email(email_str)
    if existing_user.success and existing_user.data:
        logger.warning("Autocreate blocked: user already exists", email=email_str)
        return (
            ServiceResult(
                success=False,
                message=f"A user with this email already exists: {email_str}",
                status_code=400,
            ),
            None,
        )

    existing_cand = await candidate_crud.get_candidate_by_email(email_str)
    if existing_cand.success and existing_cand.data:
        logger.warning("Autocreate blocked: candidate already exists", email=email_str)
        return (
            ServiceResult(
                success=False,
                message=f"A candidate with this email already exists: {email_str}",
                status_code=400,
            ),
            None,
        )

    role_id = get_role_id("candidate")
    if role_id is None:
        return (
            ServiceResult(
                success=False,
                message="Invalid role configuration for candidate.",
                status_code=500,
            ),
            None,
        )

    username = await _unique_username_from_email(email_str)
    user = User(
        username=username,
        email=email_str,
        password=hash_password(AUTOCREATE_PASSWORD),
        role="candidate",
        role_id=role_id,
        is_active=True,
        is_profile_complete=False,
    )

    create_u = await auth_crud.create_user(user)
    if not create_u.success:
        logger.error(
            "Autocreate create_user failed",
            email=email_str,
            error_message=create_u.message,
        )
        return (
            ServiceResult(
                success=False,
                message=create_u.message or "Failed to create user.",
                status_code=getattr(create_u, "status_code", 400) or 400,
            ),
            None,
        )

    user_row = await auth_crud.get_user_by_email(email_str)
    if not (user_row.success and user_row.data):
        logger.error("Autocreate user missing after insert", email=email_str)
        return (
            ServiceResult(
                success=False,
                message="User was created but could not be loaded.",
                status_code=500,
            ),
            None,
        )

    user_id = str(user_row.data["id"])
    ctx = _AutocreateUserFromPdfContext(
        file=file,
        pdf_bytes=pdf_bytes,
        extracted=extracted,
        email_str=email_str,
        user_id=user_id,
        username=username,
    )
    return (None, ctx)


async def autocreate_from_pdf(file: UploadFile) -> ServiceResult:
    """
    Read PDF, extract fields with AI, create candidate user (password ABC@123),
    create candidate profile, upload resume to storage + mh_candidate_resumes.
    No verification or notification emails are sent.
    """
    err, ctx = await _autocreate_user_from_pdf_file(file)
    if err is not None:
        return err
    assert ctx is not None

    extracted = ctx.extracted
    email_str = ctx.email_str
    user_id = ctx.user_id
    pdf_bytes = ctx.pdf_bytes
    username = ctx.username

    try:
        candidate_payload = _build_create_candidate_request(extracted, email_str)
    except ValidationError as exc:
        _log.error("autocreate: CreateCandidateRequest validation failed: %s", exc)
        await auth_crud.delete_user(user_id)
        return ServiceResult(
            success=False,
            message=f"Extracted profile is invalid: {exc}",
            status_code=400,
        )

    create_c = await candidate_crud.create_candidate(candidate_payload, user_id)
    if not create_c.success or not create_c.data:
        logger.error(
            "Autocreate create_candidate failed",
            email=email_str,
            user_id=user_id,
            error_message=create_c.message,
        )
        await auth_crud.delete_user(user_id)
        return ServiceResult(
            success=False,
            message=create_c.message or "Failed to create candidate profile.",
            status_code=getattr(create_c, "status_code", 400) or 400,
        )

    candidate_id = str(create_c.data.get("candidate_id"))

    file_for_s3 = _upload_file_for_s3(ctx.file, pdf_bytes)
    upload_r = await candidate_crud.upload_resume(
        file_for_s3, user_id, extracted if extracted else None
    )
    if not upload_r.success:
        logger.error(
            "Autocreate upload_resume failed",
            email=email_str,
            user_id=user_id,
            error_message=upload_r.message,
        )
        await _rollback_user_and_candidate(user_id, candidate_id)
        return ServiceResult(
            success=False,
            message=upload_r.message or "Resume upload failed.",
            status_code=getattr(upload_r, "status_code", 400) or 400,
        )

    resume_id = ""
    resume_full_url = None
    resume_secure_url = None
    if upload_r.data:
        resume_id = str(upload_r.data.get("id", ""))
        resume_full_url = upload_r.data.get("resume_url")
        base = (settings.BACKEND_URL or "http://localhost:8000").rstrip("/")
        if resume_id:
            resume_secure_url = (
                f"{base}/candidates/resume-secure/{user_id}?resume_id={resume_id}"
            )
        else:
            resume_secure_url = f"{base}/candidates/resume-secure/{user_id}"

    preview = {
        "first_name": candidate_payload.first_name,
        "last_name": candidate_payload.last_name,
        "email": email_str,
        "current_position": candidate_payload.current_position,
    }

    data = AutocreateFromPdfResponseData(
        user_id=user_id,
        candidate_id=candidate_id,
        email=email_str,
        username=username,
        resume_id=resume_id,
        resume_url=resume_full_url,
        resume_secure_url=resume_secure_url,
        extracted_preview=preview,
    )

    logger.info("Autocreate completed", user_id=user_id, candidate_id=candidate_id, email=email_str)

    return ServiceResult(
        success=True,
        message="User and candidate created; resume uploaded. Password is set to the configured default.",
        data=data.model_dump(),
    )


async def autocreate_user_resume_from_pdf(file: UploadFile) -> ServiceResult:
    """
    PDF → extract → create user (same as from-pdf) → S3 upload with the same key layout as
    upload_resume, without creating a candidate or mh_candidate_resumes row.
    Returns extracted data plus resume URLs aligned with POST /candidates/upload-resume data shape.
    """
    err, ctx = await _autocreate_user_from_pdf_file(file)
    if err is not None:
        return err
    assert ctx is not None

    resume_id = str(uuid.uuid4())
    file_for_s3 = _upload_file_for_s3(ctx.file, ctx.pdf_bytes)
    try:
        resume_url = await s3_upload_service.upload_resume(
            file_for_s3, ctx.user_id, resume_id
        )
    except Exception as exc:
        logger.error(
            "Autocreate S3 upload failed (user-only flow)",
            email=ctx.email_str,
            user_id=ctx.user_id,
            error=str(exc),
        )
        await auth_crud.delete_user(ctx.user_id)
        return ServiceResult(
            success=False,
            message=f"Failed to upload resume to storage: {exc}",
            status_code=400,
        )

    if not resume_url:
        logger.error(
            "Autocreate S3 upload returned empty URL",
            email=ctx.email_str,
            user_id=ctx.user_id,
        )
        await auth_crud.delete_user(ctx.user_id)
        return ServiceResult(
            success=False,
            message="Failed to upload resume to storage.",
            status_code=400,
        )

    base = (settings.BACKEND_URL or "http://localhost:8000").rstrip("/")
    link = f"/candidates/get-candidate-resume/{ctx.user_id}?resume_id={resume_id}"
    full_resume_url = base + link if link.startswith("/") else link
    share_resume_url = f"{base}/candidates/resume-secure/{ctx.user_id}?resume_id={resume_id}"
    resume_name = (ctx.file.filename or "").strip() or "resume.pdf"

    extracted_data = ctx.extracted if ctx.extracted else None

    payload = AutocreateUserResumeResponseData(
        user_id=ctx.user_id,
        email=ctx.email_str,
        username=ctx.username,
        id=resume_id,
        resume_url=full_resume_url,
        share_resume_url=share_resume_url,
        is_primary=True,
        name=resume_name,
        target_job_title=None,
        extracted_data=extracted_data,
    )

    logger.info(
        "Autocreate user+resume (no candidate) completed",
        user_id=ctx.user_id,
        email=ctx.email_str,
    )

    return ServiceResult(
        success=True,
        message="Resume uploaded successfully",
        data=payload.model_dump(),
    )

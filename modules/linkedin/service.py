import html
import re
from datetime import date, datetime
from typing import Any, List, Optional

import httpx

from core.config import settings
from core.schemas import ServiceResult
from dependencies.logger import Logger
from modules.jobs.crud import get_job

logger = Logger(name="LinkedInService", level="INFO")

LINKEDIN_UGC_POSTS_URL = "https://api.linkedin.com/v2/ugcPosts"
COMMENTARY_MAX_LEN = 2900
ARTICLE_DESCRIPTION_MAX_LEN = 300


def _plain_text(text: Optional[str], max_len: int) -> str:
    if not text:
        return ""
    s = html.unescape(str(text))
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len] if len(s) > max_len else s


def _format_label(value: Optional[str]) -> str:
    if not value:
        return ""
    return str(value).replace("_", " ").strip().title()


def _nested_name(obj: Any) -> str:
    if isinstance(obj, dict):
        return str(obj.get("name") or "").strip()
    return ""


def _format_list(items: Any, max_items: int = 8, max_item_len: int = 120) -> List[str]:
    if not items:
        return []
    if isinstance(items, str):
        items = [items]
    if not isinstance(items, (list, tuple)):
        return []
    lines: List[str] = []
    for item in items[:max_items]:
        line = _plain_text(str(item), max_item_len)
        if line:
            lines.append(f"• {line}")
    return lines


def _format_date(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _format_salary(job_row: dict) -> str:
    lo, hi = job_row.get("salary_min"), job_row.get("salary_max")
    currency = (job_row.get("salary_currency") or "USD").strip()
    if lo is None and hi is None:
        return ""
    if lo is not None and hi is not None:
        return f"{currency} {lo:,} – {hi:,}"
    if lo is not None:
        return f"From {currency} {lo:,}"
    return f"Up to {currency} {hi:,}"


def build_job_page_url(job_id: str) -> str:
    """Build public apply URL from env template or frontend base URL."""
    template = (getattr(settings, "LINKEDIN_JOB_URL_TEMPLATE", None) or "").strip()
    if template:
        return template.format(job_id=job_id)
    base = settings.FRONTEND_URLS[0].rstrip("/")
    return f"{base}/jobs/{job_id}"


def _job_snapshot(job_row: dict, job_page_url: str) -> dict[str, Any]:
    """Structured job fields used for LinkedIn post and API response."""
    department = _nested_name(job_row.get("department"))
    category = _nested_name(job_row.get("category"))
    return {
        "title": job_row.get("title"),
        "description": _plain_text(job_row.get("description"), 5000),
        "location": job_row.get("location"),
        "job_type": job_row.get("job_type"),
        "experience_level": job_row.get("experience_level"),
        "work_mode": job_row.get("work_mode"),
        "department": department or None,
        "category": category or None,
        "salary": _format_salary(job_row) or None,
        "education_requirements": _plain_text(job_row.get("education_requirements"), 500),
        "responsibilities": list(job_row.get("responsibilities") or []),
        "benefits": list(job_row.get("benefits") or []),
        "required_skills": list(job_row.get("required_skills") or []),
        "application_deadline": _format_date(job_row.get("application_deadline")) or None,
        "job_page_url": job_page_url,
    }


def _append_section(parts: List[str], heading: str, lines: List[str]) -> None:
    if not lines:
        return
    parts.append(heading)
    parts.extend(lines)


def _build_commentary(snapshot: dict[str, Any]) -> str:
    parts: List[str] = []

    title = snapshot.get("title") or "We're hiring"
    parts.append(f"🚀 {title}")

    meta: List[str] = []
    if snapshot.get("location"):
        meta.append(f"📍 {snapshot['location']}")
    if snapshot.get("work_mode"):
        meta.append(_format_label(snapshot["work_mode"]))
    if snapshot.get("job_type"):
        meta.append(_format_label(snapshot["job_type"]))
    if snapshot.get("experience_level"):
        meta.append(_format_label(snapshot["experience_level"]))
    if snapshot.get("department"):
        meta.append(snapshot["department"])
    if snapshot.get("category"):
        meta.append(snapshot["category"])
    if snapshot.get("salary"):
        meta.append(f"💰 {snapshot['salary']}")
    if snapshot.get("application_deadline"):
        meta.append(f"Apply by {snapshot['application_deadline']}")
    if meta:
        parts.append(" | ".join(meta))

    desc = snapshot.get("description") or ""
    if desc:
        parts.append("")
        parts.append("About the role")
        parts.append(desc)

    _append_section(
        parts,
        "Responsibilities",
        _format_list(snapshot.get("responsibilities"), max_items=6),
    )
    _append_section(
        parts,
        "Required skills",
        _format_list(snapshot.get("required_skills"), max_items=10),
    )

    education = snapshot.get("education_requirements") or ""
    if education:
        parts.append("Education")
        parts.append(education)

    _append_section(
        parts,
        "Benefits",
        _format_list(snapshot.get("benefits"), max_items=6),
    )

    parts.append("")
    parts.append(f"👉 Apply now: {snapshot['job_page_url']}")

    text = "\n".join(parts)
    if len(text) > COMMENTARY_MAX_LEN:
        text = text[: COMMENTARY_MAX_LEN - 3].rstrip() + "..."
    return text


def _build_article_description(snapshot: dict[str, Any]) -> str:
    """Short preview text for the link card (LinkedIn ~300 char limit)."""
    chunks: List[str] = []
    title = snapshot.get("title") or "Open role"
    if snapshot.get("location"):
        chunks.append(snapshot["location"])
    if snapshot.get("work_mode"):
        chunks.append(_format_label(snapshot["work_mode"]))
    desc = snapshot.get("description") or ""
    if desc:
        chunks.append(desc)
    elif snapshot.get("required_skills"):
        skills = ", ".join(str(s) for s in snapshot["required_skills"][:5])
        chunks.append(f"Skills: {skills}")
    text = f"{title} — " + " · ".join(chunks) if chunks else title
    return _plain_text(text, ARTICLE_DESCRIPTION_MAX_LEN) or title


def _ugc_article_payload(
    author_urn: str,
    commentary: str,
    job_page_url: str,
    article_title: str,
    article_description: str,
) -> dict[str, Any]:
    return {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {
                    "text": commentary,
                    "attributes": [],
                },
                "shareMediaCategory": "ARTICLE",
                "media": [
                    {
                        "status": "READY",
                        "originalUrl": job_page_url,
                        "title": {"text": article_title[:200]},
                        "description": {"text": article_description[:ARTICLE_DESCRIPTION_MAX_LEN]},
                    }
                ],
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }


async def publish_job_as_ugc_post(job_id: str) -> ServiceResult:
    """
    Load job from DB and create a LinkedIn UGC post with full job details.

    Requires env:
      LINKEDIN_ACCESS_TOKEN — OAuth token with w_member_social (profile) or
        w_organization_social (company page).
      LINKEDIN_AUTHOR_URN — e.g. urn:li:person:xxx or urn:li:organization:xxx
    """
    token = (getattr(settings, "LINKEDIN_ACCESS_TOKEN", None) or "").strip()
    author_urn = (getattr(settings, "LINKEDIN_AUTHOR_URN", None) or "").strip()
    if not token:
        return ServiceResult(
            success=False,
            message="LINKEDIN_ACCESS_TOKEN is not configured.",
        )
    if not author_urn:
        return ServiceResult(
            success=False,
            message="LINKEDIN_AUTHOR_URN is not configured (urn:li:person:... or urn:li:organization:...).",
        )

    job_res = await get_job(job_id)
    if not job_res.success or not job_res.data:
        return ServiceResult(success=False, message=job_res.message or "Job not found")

    job_row = job_res.data
    job_page_url = build_job_page_url(job_id)
    snapshot = _job_snapshot(job_row, job_page_url)

    title = (snapshot.get("title") or "Open role").strip()
    commentary = _build_commentary(snapshot)
    article_description = _build_article_description(snapshot)

    payload = _ugc_article_payload(
        author_urn=author_urn,
        commentary=commentary,
        job_page_url=job_page_url,
        article_title=title,
        article_description=article_description,
    )

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(LINKEDIN_UGC_POSTS_URL, json=payload, headers=headers)
    except httpx.RequestError as e:
        logger.error(f"LinkedIn request failed: {e}")
        return ServiceResult(success=False, message=f"LinkedIn request failed: {e}")

    post_id = resp.headers.get("x-restli-id") or resp.headers.get("X-RestLi-Id")

    if resp.status_code == 201:
        body: Any = {}
        try:
            body = resp.json() if resp.content else {}
        except Exception:
            body = {}
        ugc_id = body.get("id") or post_id
        logger.info(f"LinkedIn UGC post created for job {job_id}: {ugc_id}")
        return ServiceResult(
            success=True,
            message="Job published to LinkedIn.",
            data={
                "linkedin_post_id": ugc_id,
                "job_page_url": job_page_url,
                "job": snapshot,
                "post_text": commentary,
            },
        )

    err_text = resp.text[:2000]
    logger.warning(f"LinkedIn UGC post failed status={resp.status_code} body={err_text}")
    return ServiceResult(
        success=False,
        message=f"LinkedIn API error ({resp.status_code}): {err_text}",
    )

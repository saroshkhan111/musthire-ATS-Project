"""
Recommendation CRUD: score candidates against a job using
30% stack, 30% experience, 40% skills; +1% if candidate experience exceeds job.

Data is read only from database tables: mh_jobs and mh_candidates (no other tables).

Matching process:
- All terms are normalized: lowercased and trimmed, so "Python" and "python" are the same.
- Job terms = required_skills + responsibilities + tokenized description.
- Candidate terms = stack + skills (lists) and description tokens.
- Overlap = how many job (required) terms appear in candidate set; aliases (e.g. JS ↔ JavaScript)
  are treated as the same via SKILL_ALIASES so recommendations are language/synonym aware.
"""
import re
from typing import List, Set, Optional, Any

from db.postgresql import execute_db_action, async_execute_db_action
from core.schemas import ServiceResult
from dependencies.logger import Logger

from .model import GET_JOB_FOR_RECOMMENDATION, GET_CANDIDATES_FOR_RECOMMENDATION
from .schema import (
    RecommendationResponse,
    CandidateRecommendation,
    ScoreBreakdown,
)

logger = Logger(name="Recommendation", level="INFO")

# Weights (must sum to 1.0)
STACK_WEIGHT = 0.30
EXPERIENCE_WEIGHT = 0.30
SKILLS_WEIGHT = 0.40
EXPERIENCE_EXCEED_BONUS_PCT = 1.0  # +1% to total when candidate experience > job requirement

# Skill/stack aliases: same language or tech under different names (all lowercase).
# Each key is the canonical form; values are aliases that map to it.
# Used so "JS" matches "JavaScript", "Python" matches "python", "React.js" matches "React", etc.
SKILL_ALIASES: dict[str, Set[str]] = {
    "javascript": {"js", "ecmascript", "es6", "es2015"},
    "typescript": {"ts"},
    "python": {"py"},
    "react": {"reactjs", "react.js"},
    "node": {"nodejs", "node.js"},
    "machine learning": {"ml", "machine-learning"},
    "artificial intelligence": {"ai"},
    "vue": {"vuejs", "vue.js"},
    "angular": {"angularjs", "angular.js"},
}

# Flatten: for each alias and canonical, map to the full set (canonical + aliases)
def _build_alias_expansion() -> dict[str, Set[str]]:
    out: dict[str, Set[str]] = {}
    for canonical, aliases in SKILL_ALIASES.items():
        group = {canonical} | aliases
        for t in group:
            out[t] = group
    return out


_ALIAS_EXPANSION = _build_alias_expansion()

# Map job experience_level to minimum years expected
EXPERIENCE_LEVEL_TO_MIN_YEARS = {
    "entry": 0,
    "mid": 2,
    "senior": 5,
    "lead": 10,
    "executive": 15,
}

# UUID v4 pattern (e.g. 550e8400-e29b-41d4-a716-446655440000)
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _is_valid_uuid(s: Any) -> bool:
    if s is None:
        return False
    return bool(UUID_PATTERN.match(str(s).strip()))


def _filter_valid_candidate_ids(candidate_ids: Optional[List[str]]) -> Optional[List[str]]:
    """
    Keep only valid UUIDs. Returns None (meaning no filter) when input is None, empty,
    or all invalid (e.g. Swagger placeholder "string") so we fetch all candidates.
    """
    if not candidate_ids:
        return None
    valid = [cid for cid in candidate_ids if cid is not None and _is_valid_uuid(cid)]
    return valid if valid else None


def _normalize(s: str) -> str:
    return s.lower().strip()


def _tokenize(text: str) -> Set[str]:
    if not text:
        return set()
    normalized = _normalize(text)
    tokens = re.split(r"[\s,;.]+", normalized)
    return {t for t in tokens if len(t) > 1}


def _list_to_set(items: List[Any]) -> Set[str]:
    if not items:
        return set()
    out = set()
    for x in items:
        if x is None:
            continue
        s = str(x).strip().lower()
        if s:
            out.add(s)
    return out


def _expand_term(term: str) -> Set[str]:
    """Return term plus its aliases (e.g. 'js' -> {'js', 'javascript'}). Enables synonym matching."""
    t = _normalize(term)
    if not t:
        return set()
    return _ALIAS_EXPANSION.get(t, {t})


def _expand_terms(terms: Set[str]) -> Set[str]:
    """Expand all terms to include aliases so overlap works across synonyms."""
    out: Set[str] = set()
    for t in terms:
        out |= _expand_term(t)
    return out


def _parse_years_experience(value: Any) -> int:
    """Parse candidate years_experience (DB can be VARCHAR e.g. '3', '5 years') to int."""
    if value is None:
        return 0
    s = str(value).strip()
    if not s:
        return 0
    match = re.search(r"\d+", s)
    return int(match.group()) if match else 0


def _job_required_years(experience_level: Optional[str]) -> int:
    if not experience_level:
        return 0
    return EXPERIENCE_LEVEL_TO_MIN_YEARS.get(str(experience_level).lower(), 0)


def _build_job_terms(job: dict) -> Set[str]:
    """Build set of normalized terms from job description, responsibilities, required_skills."""
    terms = set()
    terms |= _list_to_set(job.get("required_skills") or [])
    terms |= _list_to_set(job.get("responsibilities") or [])
    desc = job.get("description") or ""
    terms |= _tokenize(desc)
    return terms


def _overlap_score(candidate_set: Set[str], job_terms: Set[str], job_required_skills: Set[str]) -> float:
    """
    Score 0-1: how well candidate set matches job (alias-aware).
    Uses job_required_skills for denominator when present; else job_terms.
    A job term counts as matched if the candidate has that term or any alias
    (e.g. "JS" matches "JavaScript", "Python" matches "python").
    """
    if not job_terms and not job_required_skills:
        return 1.0
    terms_to_match = job_required_skills if job_required_skills else job_terms
    denom = max(len(terms_to_match), 1)
    expanded_candidate = _expand_terms(candidate_set)
    match_count = sum(1 for jt in terms_to_match if _expand_term(jt) & expanded_candidate)
    return min(1.0, match_count / denom)


def _experience_score(candidate_years: int, job_min_years: int) -> float:
    """Return 1.0 if candidate meets or exceeds job requirement, else proportional (capped 1.0)."""
    if job_min_years <= 0:
        return 1.0
    if candidate_years >= job_min_years:
        return 1.0
    return min(1.0, candidate_years / job_min_years)


def _score_candidate(
    candidate: dict,
    job: dict,
    job_terms: Set[str],
    job_required_skills: Set[str],
    job_min_years: int,
) -> tuple[ScoreBreakdown, bool]:
    """
    Compute score breakdown and whether candidate experience exceeds job.
    Returns (ScoreBreakdown, experience_exceeds_job).
    """
    c_stack = _list_to_set(candidate.get("stack") or [])
    c_skills = _list_to_set(candidate.get("skills") or [])
    c_years = _parse_years_experience(candidate.get("years_experience"))

    stack_raw = _overlap_score(c_stack, job_terms, job_required_skills)
    skills_raw = _overlap_score(c_skills, job_terms, job_required_skills)
    exp_raw = _experience_score(c_years, job_min_years)

    stack_pct = round(stack_raw * (STACK_WEIGHT * 100), 2)
    experience_pct = round(exp_raw * (EXPERIENCE_WEIGHT * 100), 2)
    skills_pct = round(skills_raw * (SKILLS_WEIGHT * 100), 2)
    bonus_pct = EXPERIENCE_EXCEED_BONUS_PCT if (job_min_years > 0 and c_years > job_min_years) else 0.0

    total = stack_pct + experience_pct + skills_pct + bonus_pct
    breakdown = ScoreBreakdown(
        stack_score_pct=stack_pct,
        experience_score_pct=experience_pct,
        skills_score_pct=skills_pct,
        experience_bonus_pct=bonus_pct,
        total_score_pct=round(total, 2),
    )
    experience_exceeds = job_min_years > 0 and c_years > job_min_years
    return breakdown, experience_exceeds


async def get_job_for_recommendation(job_id: str) -> ServiceResult:
    """Fetch a single job from mh_jobs only (description, responsibilities, required_skills, experience_level)."""
    result = await async_execute_db_action(
        GET_JOB_FOR_RECOMMENDATION,
        (job_id,),
        fetchone=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    return result


async def get_candidates_for_recommendation(
    candidate_ids: Optional[List[str]] = None,
) -> ServiceResult:
    """Fetch candidates from mh_candidates only. Invalid or placeholder values (e.g. 'string') are ignored; then we use only valid UUIDs or no filter."""
    filtered_ids = _filter_valid_candidate_ids(candidate_ids)

    filter_clause = ""
    params: List[Any] = []
    if filtered_ids:
        placeholders = ",".join(["%s"] * len(filtered_ids))
        filter_clause = f"AND id IN ({placeholders})"
        params = list(filtered_ids)
    params = params + [500, 0]
    query = GET_CANDIDATES_FOR_RECOMMENDATION.format(filter_clause=filter_clause)
    result = await async_execute_db_action(
        query,
        tuple(params),
        fetchall=True,
        commit=False,
        logger=logger,
        ServiceResult=ServiceResult,
    )
    return result


async def get_recommendations(job_id: str, candidate_ids: Optional[List[str]] = None) -> ServiceResult:
    """
    For the given job, score all (or selected) candidates.
    Scoring: 30% stack, 30% experience, 40% skills; +1% if candidate experience exceeds job.
    """
    job_result = await get_job_for_recommendation(job_id)
    if not job_result.success or not job_result.data:
        return ServiceResult(success=False, message="Job not found", status_code=404)

    job = job_result.data
    job_title = job.get("title") or ""

    candidates_result = await get_candidates_for_recommendation(candidate_ids)
    if not candidates_result.success:
        return ServiceResult(success=False, message=candidates_result.message or "Failed to fetch candidates")

    candidates = candidates_result.data or []

    job_terms = _build_job_terms(job)
    job_required_skills = _list_to_set(job.get("required_skills") or [])
    job_min_years = _job_required_years(job.get("experience_level"))

    results: List[CandidateRecommendation] = []
    for c in candidates:
        cid = str(c.get("id", ""))
        name = f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip() or cid
        breakdown, experience_exceeds = _score_candidate(
            c, job, job_terms, job_required_skills, job_min_years
        )
        results.append(
            CandidateRecommendation(
                candidate_id=cid,
                candidate_name=name,
                job_id=job_id,
                job_title=job_title,
                score_breakdown=breakdown,
                experience_exceeds_job=experience_exceeds,
            )
        )

    # Sort by total score descending
    results.sort(key=lambda r: r.score_breakdown.total_score_pct, reverse=True)

    payload = RecommendationResponse(
        job_id=job_id,
        job_title=job_title,
        recommendations=results,
    )
    return ServiceResult(success=True, message="Recommendations computed", data=payload)

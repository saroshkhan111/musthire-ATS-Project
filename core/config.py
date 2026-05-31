# core/config.py
from pathlib import Path
from typing import List, Tuple

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings

# Resolve .env regardless of process cwd (must-hire-backend/.env or api/.env)
_CONFIG_PATH = Path(__file__).resolve()
_REPO_ROOT = _CONFIG_PATH.parent.parent.parent
_API_ROOT = _CONFIG_PATH.parent.parent
_DOTENV_FILES: Tuple[str, ...] = tuple(
    str(p)
    for p in (_REPO_ROOT / ".env", _API_ROOT / ".env")
    if p.is_file()
)


class Settings(BaseSettings):
    # Application Info
    APP_NAME: str = "MustHire Api"
    DESCRIPTION: str = "Intelligent Job Marketplace "
    VERSION: str = Field(default="1.0.0")
    CSRF_TOKEN_EXPIRATION_HOURS: int = Field(default=1)
    BUCKET_NAME: str = Field(default="")
    SECRET_KEY: str = Field(default="")
    EMAIL_USER: str = Field(default="")
    EMAIL_PASSWORD: str = Field(default="")
    ENV: str = Field(default="dev")
    """Override frontend base URL (e.g. http://localhost:3000). Used for CORS and interview redirects."""
    FRONTEND_URL: str = Field(default="")
    """Public API base URL (no trailing slash). Used for OAuth redirect_uri and share links."""
    BACKEND_URL: str = Field(default="")

    @model_validator(mode="after")
    def _normalize_backend_url(self) -> "Settings":
        url = (self.BACKEND_URL or "").strip().rstrip("/")

        if not url:
            if self.LOCAL:
                url = "http://localhost:8000"
            else:
                host = f"{self.ENV.lower()}-api-hiring.must.company"
                url = f"https://{host.lstrip('/')}"
        elif not url.startswith(("http://", "https://")):
            url = "https://" + url.lstrip("/")

        object.__setattr__(self, "BACKEND_URL", url.rstrip("/"))
        return self

    # Relative resume paths in DB are prefixed with this for AI HTTP fetch. Empty: LOCAL → https://{ENV}-api-hiring.must.company; else BACKEND_URL. Override e.g. http://localhost:8000 if local S3 works.
    RESUME_FETCH_BASE_URL: str = Field(default="")

    @property
    def resume_fetch_base_url(self) -> str:
        """Base for relative `mh_candidate_resumes.resume_url` when calling compare_resume_with_jd."""
        raw = (self.RESUME_FETCH_BASE_URL or "").strip()
        if raw:
            if not raw.startswith(("http://", "https://")):
                raw = "https://" + raw.lstrip("/")
            return raw.rstrip("/")
        if self.LOCAL:
            return f"https://{self.ENV.lower()}-api-hiring.must.company".rstrip("/")
        return (self.BACKEND_URL or "http://localhost:8000").rstrip("/")

    @property
    def FRONTEND_URLS(self) -> List[str]:
        """
        Return a list of allowed frontend URLs for CORS and redirects.
        """
        override = (self.FRONTEND_URL or "").strip().rstrip("/")
        if override:
            if not override.startswith(("http://", "https://")):
                override = "http://" + override.lstrip("/")
            urls = [override]
            if "localhost" not in override:
                urls.append("http://localhost:3000")
            return urls

        env_name = self.ENV.lower()
        frontend_url = "hiring.must.company" if env_name == "prd" else f"{env_name}-hiring.must.company"

        if self.LOCAL:
            main_url = "http://localhost:3000"
        else:
            if not frontend_url.startswith(("http://", "https://")):
                main_url = "https://" + frontend_url.lstrip("/")
            else:
                main_url = frontend_url
        urls = [main_url.rstrip("/")]
        if "localhost" not in main_url:
            urls.append("http://localhost:3000")
        return urls

    # Google AI
    GOOGLE_API_KEY: str = Field(default="")
    GOOGLE_API_KEY2: str = Field(
        default="",
        description="Second Gemini key, used when GOOGLE_API_KEY fails (quota, auth, etc.).",
    )
    GEN_AI_MODEL_NAME: str = Field(default="gemini-2.5-flash-lite")
    GEN_AI_MODEL_NAME_FLASH: str = Field(default="gemini-2.5-flash")

    # Google OAuth (Sign in with Google + callback flow)
    GOOGLE_OAUTH_CLIENT_ID: str = Field(default="")
    GOOGLE_OAUTH_CLIENT_SECRET: str = Field(default="")
    """Redirect URI registered in Google Cloud (e.g. http://localhost:8000/auth/callback/google)."""
    GOOGLE_OAUTH_REDIRECT_URI: str = Field(default="")
    """Frontend URL to redirect to after Google callback. Tokens are in URL fragment (#access_token=...)."""
    GOOGLE_OAUTH_FRONTEND_SUCCESS_URL: str = Field(default="")
    """Register in Google Cloud: {BACKEND_URL}/auth/callback/google-resume-view — browser resume PDF flow."""
    GOOGLE_OAUTH_RESUME_VIEW_REDIRECT_URI: str = Field(default="")
    """Register in Google Cloud: {BACKEND_URL}/auth/callback/google-interview-report — interview HTML report."""
    GOOGLE_OAUTH_INTERVIEW_REPORT_REDIRECT_URI: str = Field(default="")
    """Optional: set hosted domain (Google Workspace) hint, e.g. must.company — adds hd= to OAuth."""
    GOOGLE_OAUTH_HOSTED_DOMAIN: str = Field(default="")

    # Google Calendar + Meet (interview scheduling via service account)
    GOOGLE_CALENDAR_ENABLED: bool = Field(default=False)
    """Optional when GOOGLE_CALENDAR_REFRESH_TOKEN + OAuth client are set (those imply Calendar is on)."""
    GOOGLE_CALENDAR_DISABLED: bool = Field(default=False)
    """Force-disable Calendar + Meet even if credentials exist."""
    GOOGLE_CALENDAR_SERVICE_ACCOUNT_JSON: str = Field(default="")
    """Path to the service account JSON key file, or the raw JSON string."""
    GOOGLE_CALENDAR_IMPERSONATE_USER: str = Field(default="")
    """Optional: Workspace user email for domain-wide delegation (events on their calendar)."""
    GOOGLE_CALENDAR_CALENDAR_ID: str = Field(default="primary")
    """Calendar ID to insert events into (usually 'primary' for the impersonated or SA calendar)."""
    GOOGLE_CALENDAR_REFRESH_TOKEN: str = Field(
        default="",
        validation_alias=AliasChoices(
            "GOOGLE_CALENDAR_REFRESH_TOKEN",
            "GOOGLE_CALENDAR_OAUTH_REFRESH_TOKEN",
            "REFRESH_TOKEN",
        ),
    )
    """OAuth refresh token with Calendar scope. Same OAuth client as GOOGLE_OAUTH_CLIENT_ID."""

    # OpenAI (Fallback Provider)
    OPENAI_API_KEY: str = Field(default="")
    OPENAI_MODEL_NAME: str = Field(default="gpt-4o-mini")

    # AI Provider Settings
    AI_PRIMARY_PROVIDER: str = Field(default="gemini")
    AI_FALLBACK_ENABLED: bool = Field(default=False)

    # Environment
    LOCAL: bool = Field(default=False)
    LOCAL_SECRET_KEY: str = Field(default="")
    DB_HOST: str = Field(default="")
    DB_PORT: str = Field(default="")
    DB_USER: str = Field(default="")
    DB_PASSWORD: str = Field(default="")
    DB_NAME: str = Field(default="mh_db")
    DB_POOL_MIN_CONN: int = Field(default=5)
    DB_POOL_MAX_CONN: int = Field(default=50)
    APP_PORT: int = Field(default=8000)
    RUN_MIGRATIONS: bool = Field(
        default=False,
        description="When true, startup/Lambda run DB migrations. Set false only if you apply schema elsewhere (common in prod). Must be true on AWS Lambda if this process should migrate the DB.",
    )
    MIGRATION_SKIP_WHEN_UP_TO_DATE: bool = Field(
        default=False,
        description="When RUN_MIGRATIONS is true: if Tmigration log has all steps last_ok and Hold (mh_status) is present, skip re-running steps.",
    )
    MIGRATION_RUN_SHARE_RESUME_BACKFILL: bool = Field(
        default=False,
        description="When true, full migration runs the Backfill share_resume_url step (modules.utils.resum). Set false to skip unless you pass --steps explicitly.",
    )
    LOG_LEVEL: str = Field(
        default="INFO",
        description="Root log level: DEBUG, INFO, WARNING, ERROR.",
    )

    APPLICATION_SCORE_REPROCESS_ONLY_PENDING_MATCH: bool = Field(default=True)
    APPLICATION_SCORE_REPROCESS_LOOKBACK_HOURS: float = Field(default=168.0)

    # Authentication
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_DAYS: int = 7
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # GET /candidates/resume-secure/... — allow only JWT users whose email ends with @{domain}
    RESUME_SECURE_ALLOWED_EMAIL_DOMAIN: str = Field(default="must.company")

    # AWS
    AWS_ACCESS_KEY: str = Field(default="")
    AWS_SECRET_KEY: str = Field(default="")
    AWS_TOKEN: str = Field(default="")
    AWS_REGION: str = Field(default="ap-northeast-2")
    S3_BUCKET_NAME: str = Field(default="dev-must-company-resume")

    # Sentry
    SENTRY_DSN: str = Field(default="")
    SENTRY_ENV: str = Field(default="development")

    # LinkedIn (UGC Posts — promote jobs on profile or company page)
    LINKEDIN_CLIENT_ID: str = Field(default="", description="LinkedIn app client ID (OAuth; optional if you only set a static access token).")
    LINKEDIN_CLIENT_SECRET: str = Field(default="", description="LinkedIn app client secret.")
    LINKEDIN_ACCESS_TOKEN: str = Field(default="", description="OAuth access token with w_member_social or w_organization_social.")
    LINKEDIN_AUTHOR_URN: str = Field(
        default="",
        description="Post author: urn:li:person:{id} or urn:li:organization:{id} (must match token scopes).",
    )
    LINKEDIN_JOB_URL_TEMPLATE: str = Field(
        default="",
        description="Optional. Public job URL with {job_id} placeholder. If empty, uses FRONTEND_URLS[0]/jobs/{job_id}.",
    )

    class Config:
        env_file = _DOTENV_FILES if _DOTENV_FILES else ("../.env",)
        env_file_encoding = "utf-8"
        extra = "ignore"
        case_sensitive = False

# single global settings instance
settings = Settings()


def google_gemini_api_keys_from(settings_obj: Settings) -> list[str]:
    """Non-empty Gemini API keys in order: primary, then GOOGLE_API_KEY2."""
    keys: list[str] = []
    for raw in (
        getattr(settings_obj, "GOOGLE_API_KEY", "") or "",
        getattr(settings_obj, "GOOGLE_API_KEY2", "") or "",
    ):
        v = str(raw).strip()
        if v:
            keys.append(v)
    return keys

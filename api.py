import logging
import warnings

# google-auth warns on Python 3.9 EOL; keep logs readable until the runtime is upgraded.
warnings.filterwarnings(
    "ignore",
    message=r".*past its end of life.*",
    category=FutureWarning,
    module=r"google\.(auth|oauth2)",
)

from dotenv import load_dotenv

load_dotenv()

from core.config import settings
from core.logging_config import configure_logging
from core.api_failure_logging import api_failure_logging_middleware

configure_logging(settings)

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from modules.utils.cfrf_token import validate_csrf_token, create_csrf_token
from db.postgresql import postgresql_queries

from modules.auth.routers import router as auth_route
from modules.jobs.routers import router as jobs_router
from modules.interviews.routes import router as interviews_router
from modules.candidate.routers import router as candidates_router
from modules.applications.routers import router as applications_router
from modules.resume.routers import router as resume_router, resumes_router
from modules.dashboards.hr.routers import router as dashboard_router
from modules.dashboards.candidate.routers import router as candidate_dashboard_router
from modules.dashboards.manager.routers import router as manager_dashboard_router
from modules.categories.routers import router as categories_router
from modules.departments.routers import router as departments_router
from modules.ai_interview.routes import router as ai_interview_router
from modules.ai_report.routes import router as ai_report_router
from modules.autocreate.routes import router as autocreate_router
from modules.recomendation.route import router as recomendation_router
from modules.linkedin.routers import router as linkedin_router


# ================================
# Rate Limiter setup
# ================================
limiter = Limiter(key_func=get_remote_address)

# ================================
# Security Scheme for Swagger UI
# ================================
security_scheme = HTTPBearer()


# ================================
# App Lifespan — Pool init & close
# ================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure database is created and migrations are applied (if enabled)
    try:
        # When running as a package (uvicorn api:app from project root)
        from .main import check_and_setup_database  # type: ignore
    except ImportError:
        # When executed as a script (python api.py or similar)
        from main import check_and_setup_database  # type: ignore

    if not check_and_setup_database():
        raise RuntimeError("Database setup / migration failed")

    postgresql_queries.init_pool(
        minconn=settings.DB_POOL_MIN_CONN,
        maxconn=settings.DB_POOL_MAX_CONN,
    )
    
    # Auto-migrate: add extracted_data column if not exists
    from modules.candidate.crud import (
        ensure_extracted_data_column,
        ensure_share_resume_url_column,
        migrate_expected_salary_to_varchar,
    )
    await ensure_extracted_data_column()
    await ensure_share_resume_url_column()
    await migrate_expected_salary_to_varchar()

    from modules.ai_report.oauth import interview_report_redirect_uri
    from modules.auth.resume_view_browser import resume_view_redirect_uri

    log = logging.getLogger(__name__)
    log.info(
        "Google OAuth redirect URIs (register both in Google Cloud): resume-view=%s interview-report=%s",
        resume_view_redirect_uri(),
        interview_report_redirect_uri(),
    )

    yield
    postgresql_queries.close_pool()


app = FastAPI(
    title=settings.APP_NAME,
    description=settings.DESCRIPTION,
    version=settings.VERSION,
    lifespan=lifespan,
    swagger_ui_init_oauth={
        "usePkceWithAuthorizationCodeGrant": False,
    }
)

# Attach limiter to app
app.state.limiter = limiter

# CORS configuration
origins = [
    "https://stg-hiring.must.company",
    "https://hiring.must.company",
    "https://dev-hiring.must.company",
    "https://hiring.must.company",
    "http://localhost:3000"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Session-Timeout", "X-Logout-Reason", "X-New-Access-Token", "X-Token-Updated"],
)

# ================================
# CSRF Protection Middleware
# ================================
# Public endpoints that don't require CSRF tokens
CSRF_EXEMPT_PATHS = {
    "/",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/check-cors",
    "/csrf-token",
    "/auth/login",
    "/auth/register",
    "/auth/verify-email",
    "/auth/send-verification-email",
    "/auth/refresh-token",
    "/auth/forgot-password",
    "/auth/reset-password",
}

# HTTP methods that require CSRF protection
CSRF_PROTECTED_METHODS = {"POST", "PUT", "DELETE", "PATCH"}


@app.middleware("http")
async def csrf_protection_middleware(request: Request, call_next):
    """
    Middleware to validate CSRF tokens for state-changing HTTP methods.
    Exempts public endpoints like login, register, and token endpoints.
    Also exempts requests from Swagger UI (/docs) so Try it out works without pasting CSRF.
    """
    if request.url.path in CSRF_EXEMPT_PATHS:
        return await call_next(request)

    # Exempt requests from Swagger/ReDoc UI so "Try it out" works (Bearer + optional CSRF)
    base = str(request.base_url).rstrip("/")
    referer = (request.headers.get("referer") or request.headers.get("Referer") or "")
    origin = (request.headers.get("origin") or request.headers.get("Origin") or "")
    from_docs = (
        (base in referer and ("/docs" in referer or "/redoc" in referer))
        or (origin == base or origin == base + "/")
    )
    # Localhost: exempt so Swagger works even when browser omits Referer/Origin
    if request.url.hostname in ("localhost", "127.0.0.1"):
        from_docs = True
    if from_docs:
        return await call_next(request)

    if request.method in CSRF_PROTECTED_METHODS:
        csrf_token = request.headers.get("X-CSRF-Token")
        try:
            validate_csrf_token(csrf_token, raise_exception=True)
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={
                    "message": exc.detail,
                    "status_code": exc.status_code,
                    "data": None,
                },
            )

    return await call_next(request)


# ================================
# Exception handlers
# ================================
@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    is_idle_timeout = False
    logout_required = False
    message = ""

    if isinstance(exc.detail, dict):
        message = exc.detail.get("message", str(exc.detail))
        is_idle_timeout = exc.detail.get("session_timeout", False)
        logout_required = exc.detail.get("logout_required", False)
    else:
        message = str(exc.detail) if exc.detail else "An error occurred"
        if exc.headers and exc.headers.get("X-Session-Timeout") == "idle":
            is_idle_timeout = True
            logout_required = True

    content = {
        "message": message,
        "status_code": exc.status_code,
        "data": None,
    }

    if is_idle_timeout:
        content["session_timeout"] = True
        content["logout_required"] = True
        content["reason"] = "idle_timeout"

    response = JSONResponse(
        status_code=exc.status_code,
        content=content,
    )

    if exc.headers:
        for key, value in exc.headers.items():
            if key.startswith("X-"):
                response.headers[key] = value

    return response

@app.exception_handler(404)
async def not_found_exception_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"status_code": 404, "message": f"Not Found {request.url.path}"},
    )

@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={"message": "Rate limit exceeded. Try again later."}
    )

# ================================
# Global rate limiting middleware
# ================================
@app.middleware("http")
async def global_rate_limit(request: Request, call_next):
    from slowapi.errors import RateLimitExceeded

    route_limiter = limiter.shared_limit("10000/minute", scope="global")
    try:
        response = await route_limiter(call_next)(request)
        return response
    except RateLimitExceeded as e:
        return JSONResponse(
            status_code=429,
            content={"message": "Rate limit exceeded. Try again later."}
        )

# ================================
# Session Activity Update Middleware
# ================================
@app.middleware("http")
async def session_activity_middleware(request: Request, call_next):
    """
    Middleware to add refreshed access token to response headers
    when session activity is updated.
    """
    response = await call_next(request)

    if hasattr(request.state, 'new_access_token'):
        response.headers["X-New-Access-Token"] = request.state.new_access_token
        response.headers["X-Token-Updated"] = "true"

    return response


# Outermost HTTP middleware: logs final status after inner middleware and routes.
@app.middleware("http")
async def api_failure_response_logging_middleware(request: Request, call_next):
    return await api_failure_logging_middleware(request, call_next)


# ================================
# Include routers (modules)
# ================================
app.include_router(auth_route)
app.include_router(jobs_router)
app.include_router(candidates_router)
app.include_router(applications_router)
app.include_router(resume_router)
app.include_router(resumes_router)
app.include_router(dashboard_router)
app.include_router(candidate_dashboard_router)
app.include_router(categories_router)
app.include_router(departments_router)
app.include_router(manager_dashboard_router)
app.include_router(interviews_router)
app.include_router(ai_interview_router)
app.include_router(ai_report_router)
app.include_router(autocreate_router)
app.include_router(linkedin_router)
# app.include_router(recomendation_router)


# ================================
# Configure OpenAPI Schema for Swagger UI (After routes are included)
# ================================
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    from fastapi.openapi.utils import get_openapi
    openapi_schema = get_openapi(
        title=settings.APP_NAME,
        version=settings.VERSION,
        description=settings.DESCRIPTION,
        routes=app.routes,
    )
    if "components" not in openapi_schema:
        openapi_schema["components"] = {}
    openapi_schema["components"]["securitySchemes"] = {
        "HTTPBearer": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Enter your JWT token (without 'Bearer' prefix)"
        },
        "X-CSRF-Token": {
            "type": "apiKey",
            "in": "header",
            "name": "X-CSRF-Token",
            "description": "For Swagger: 1) Execute GET /csrf-token, 2) Copy 'csrf_token' from response, 3) Paste here. (Requests from /docs or localhost are exempt so Try it out works with Bearer only if needed.)"
        }
    }

    if "paths" in openapi_schema:
        for path, methods in openapi_schema["paths"].items():
            for method, operation in methods.items():
                if isinstance(operation, dict):
                    if "dependencies" in operation or any(
                        "get_current_user" in str(dep) or "require_roles" in str(dep)
                        for dep in operation.get("dependencies", [])
                    ):
                        if "security" not in operation:
                            operation["security"] = [{"HTTPBearer": [], "X-CSRF-Token": []}]
                    if "parameters" in operation:
                        for param in operation["parameters"]:
                            if isinstance(param, dict) and param.get("name") == "current_user":
                                if "security" not in operation:
                                    operation["security"] = [{"HTTPBearer": [], "X-CSRF-Token": []}]
                                break

    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi


@app.get("/")
async def root():
    return RedirectResponse(url="/docs")


@app.get("/check-cors")
async def check_cors(request: Request):
    origin = request.headers.get("origin")
    return {"origin": origin, "message": "This request reached the server"}


@app.get("/csrf-token")
async def get_csrf_token():
    """
    Get a CSRF token for use in subsequent requests.
    Clients should include this token in the X-CSRF-Token header for POST, PUT, DELETE, PATCH requests.
    """
    token = create_csrf_token()
    return {"csrf_token": token, "message": "Include this token in X-CSRF-Token header for state-changing requests"}

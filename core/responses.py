"""
Centralized Response Classes for MustHire API
=============================================
Standardized response handling for all API endpoints.
Provides consistent error messages and status codes.
"""

from typing import Any, Optional, Dict
from fastapi import status
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from enum import Enum


# =============================================================================
# Status Code Constants
# =============================================================================

class StatusCode:
    """HTTP Status Code Constants"""
    # Success
    OK = status.HTTP_200_OK
    CREATED = status.HTTP_201_CREATED
    ACCEPTED = status.HTTP_202_ACCEPTED
    NO_CONTENT = status.HTTP_204_NO_CONTENT
    
    # Client Errors
    BAD_REQUEST = status.HTTP_400_BAD_REQUEST
    UNAUTHORIZED = status.HTTP_401_UNAUTHORIZED
    FORBIDDEN = status.HTTP_403_FORBIDDEN
    NOT_FOUND = status.HTTP_404_NOT_FOUND
    METHOD_NOT_ALLOWED = status.HTTP_405_METHOD_NOT_ALLOWED
    CONFLICT = status.HTTP_409_CONFLICT
    UNPROCESSABLE_ENTITY = status.HTTP_422_UNPROCESSABLE_ENTITY
    TOO_MANY_REQUESTS = status.HTTP_429_TOO_MANY_REQUESTS
    
    # Server Errors
    INTERNAL_SERVER_ERROR = status.HTTP_500_INTERNAL_SERVER_ERROR
    NOT_IMPLEMENTED = status.HTTP_501_NOT_IMPLEMENTED
    BAD_GATEWAY = status.HTTP_502_BAD_GATEWAY
    SERVICE_UNAVAILABLE = status.HTTP_503_SERVICE_UNAVAILABLE


# =============================================================================
# Error Messages (Standardized)
# =============================================================================

class ErrorMessage:
    """Standardized Error Messages"""
    # Authentication Errors (401)
    INVALID_CREDENTIALS = "Invalid email or password"
    TOKEN_EXPIRED = "Token has expired. Please login again"
    TOKEN_INVALID = "Invalid or malformed token"
    TOKEN_MISSING = "Authentication token is required"
    SESSION_EXPIRED = "Session has expired. Please login again"
    
    # Authorization Errors (403)
    ACCESS_DENIED = "Access denied. You don't have permission to access this resource"
    ADMIN_REQUIRED = "Admin access required for this operation"
    HR_REQUIRED = "HR access required for this operation"
    MANAGER_REQUIRED = "Manager access required for this operation"
    ROLE_NOT_ALLOWED = "Your role does not have permission to perform this action"
    ACCOUNT_DEACTIVATED = "Your account has been deactivated"
    EMAIL_NOT_VERIFIED = "Please verify your email before accessing this resource"
    
    # Not Found Errors (404)
    USER_NOT_FOUND = "User not found"
    JOB_NOT_FOUND = "Job not found"
    APPLICATION_NOT_FOUND = "Application not found"
    CANDIDATE_NOT_FOUND = "Candidate not found"
    INTERVIEW_NOT_FOUND = "Interview not found"
    DEPARTMENT_NOT_FOUND = "Department not found"
    CATEGORY_NOT_FOUND = "Category not found"
    RESOURCE_NOT_FOUND = "Requested resource not found"
    STATUS_NOT_FOUND = "No statuses found"
    
    # Validation Errors (400)
    INVALID_INPUT = "Invalid input data"
    MISSING_REQUIRED_FIELD = "Missing required field"
    INVALID_EMAIL_FORMAT = "Invalid email format"
    INVALID_PASSWORD_FORMAT = "Password must be at least 8 characters"
    INVALID_DATE_FORMAT = "Invalid date format. Use YYYY-MM-DD"
    INVALID_FILE_TYPE = "Invalid file type. Only PDF, DOC, and DOCX files are allowed"
    FILE_TOO_LARGE = "File size exceeds maximum limit of 5MB"
    RESUME_UPLOAD_LIMIT_REACHED = "You cannot upload more than 5 resumes. Please delete an existing resume to upload a new one."
    INVALID_ACTION = "Invalid action specified"
    
    # Conflict Errors (409)
    EMAIL_ALREADY_EXISTS = "User with this email already exists"
    USERNAME_ALREADY_EXISTS = "Username already taken"
    DUPLICATE_APPLICATION = "You have already applied for this job"
    DUPLICATE_ENTRY = "Duplicate entry found"
    
    # Server Errors (500)
    INTERNAL_ERROR = "An unexpected error occurred. Please try again later"
    DATABASE_ERROR = "Database operation failed"
    SERVICE_UNAVAILABLE = "Service temporarily unavailable"
    EXTERNAL_SERVICE_ERROR = "External service error"
    UPLOAD_FAILED = "Failed to upload file. Please try again"
    UPLOAD_SESSION_FAILED = "Failed to start upload session"
    UPLOAD_COMPLETION_FAILED = "Failed to complete upload"

    # AI Service Errors
    AI_UNAVAILABLE = "AI-powered features are temporarily unavailable. Please try again later or proceed manually."
    AI_JD_UNAVAILABLE = "AI-powered job creation is temporarily unavailable. Please create the job manually or try again later."
    AI_INTERVIEW_UNAVAILABLE = "AI interview features are temporarily unavailable. Please try again later."
    AI_QUOTA_EXCEEDED = "AI service quota exceeded. Please try again in a few minutes"

    AI_INTERVIEW_NOT_ENABLED = "AI interview is not enabled for this interview."
    AI_INTERVIEW_QUESTIONS_NOT_CONFIGURED = "AI interview questions are not configured for this job."
    AI_INTERVIEW_QUESTIONS_NOT_FOUND = "AI interview questions not found."
    AI_INTERVIEW_QUESTIONS_ACCESS_DENIED = "Only HR, Admin, or Manager can view AI interview questions."
    AI_INTERVIEW_QUESTION_GENERATION_FAILED ="AI could not generate interview questions for this job. Please try again later."



    # Google OAuth (401 / 503)
    GOOGLE_TOKEN_INVALID = "Invalid or malformed Google token"
    GOOGLE_TOKEN_EXPIRED = "Google token has expired"
    GOOGLE_OAUTH_NOT_CONFIGURED = "Google OAuth is not configured"
    GOOGLE_TOKEN_MISSING_EMAIL = "Google token does not contain email"
    
    # Success Messages
    SUCCESS = "Operation completed successfully"
    CREATED = "Resource created successfully"
    UPDATED = "Resource updated successfully"
    DELETED = "Resource deleted successfully"
    LOGIN_SUCCESS = "Login successful"
    LOGOUT_SUCCESS = "Logout successful"
    EMAIL_SENT = "Email sent successfully"
    PASSWORD_RESET = "Password reset successfully"


# =============================================================================
# API Response Class
# =============================================================================

class APIResponse(JSONResponse):
    """
    Centralized API Response Class
    
    Usage:
        # Success Response
        return APIResponse.success(data=user_data, message="User fetched")
        
        # Error Response
        return APIResponse.error(
            status_code=StatusCode.NOT_FOUND,
            message=ErrorMessage.USER_NOT_FOUND
        )
        
        # Unauthorized Response
        return APIResponse.unauthorized(message="Token expired")
        
        # Forbidden Response
        return APIResponse.forbidden(message="Admin only")
    """
    
    def __init__(
        self,
        data: Any = None,
        status_code: int = StatusCode.OK,
        success: bool = True,
        message: str = "",
        errors: Optional[Dict] = None
    ) -> None:
        content = {
            "success": success,
            "message": message,
            "status_code": status_code,
            "data": jsonable_encoder(data) if data is not None else None,
        }
        
        if errors:
            content["errors"] = errors
            
        super().__init__(content=content, status_code=status_code)
    
    # -------------------------------------------------------------------------
    # Success Responses
    # -------------------------------------------------------------------------
    
    @classmethod
    def success(
        cls, 
        data: Any = None, 
        message: str = ErrorMessage.SUCCESS,
        status_code: int = StatusCode.OK
    ) -> "APIResponse":
        """Return success response with data"""
        return cls(
            data=data,
            success=True,
            message=message,
            status_code=status_code
        )
    
    @classmethod
    def created(
        cls, 
        data: Any = None, 
        message: str = ErrorMessage.CREATED
    ) -> "APIResponse":
        """Return 201 Created response"""
        return cls(
            data=data,
            success=True,
            message=message,
            status_code=StatusCode.CREATED
        )
    
    @classmethod
    def no_content(cls, message: str = "No content") -> "APIResponse":
        """Return 204 No Content response"""
        return cls(
            success=True,
            message=message,
            status_code=StatusCode.NO_CONTENT
        )
    
    # -------------------------------------------------------------------------
    # Error Responses
    # -------------------------------------------------------------------------
    
    @classmethod
    def error(
        cls,
        message: str = ErrorMessage.INTERNAL_ERROR,
        status_code: int = StatusCode.BAD_REQUEST,
        data: Any = None,
        errors: Optional[Dict] = None
    ) -> "APIResponse":
        """Return generic error response"""
        return cls(
            data=data,
            success=False,
            message=message,
            status_code=status_code,
            errors=errors
        )
    
    @classmethod
    def bad_request(
        cls, 
        message: str = ErrorMessage.INVALID_INPUT,
        errors: Optional[Dict] = None
    ) -> "APIResponse":
        """Return 400 Bad Request response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.BAD_REQUEST,
            errors=errors
        )
    
    @classmethod
    def unauthorized(
        cls, 
        message: str = ErrorMessage.INVALID_CREDENTIALS
    ) -> "APIResponse":
        """Return 401 Unauthorized response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.UNAUTHORIZED
        )
    
    @classmethod
    def forbidden(
        cls, 
        message: str = ErrorMessage.ACCESS_DENIED
    ) -> "APIResponse":
        """Return 403 Forbidden response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.FORBIDDEN
        )
    
    @classmethod
    def not_found(
        cls, 
        message: str = ErrorMessage.RESOURCE_NOT_FOUND
    ) -> "APIResponse":
        """Return 404 Not Found response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.NOT_FOUND
        )
    
    @classmethod
    def conflict(
        cls, 
        message: str = ErrorMessage.DUPLICATE_ENTRY
    ) -> "APIResponse":
        """Return 409 Conflict response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.CONFLICT
        )
    
    @classmethod
    def validation_error(
        cls, 
        message: str = ErrorMessage.INVALID_INPUT,
        errors: Optional[Dict] = None
    ) -> "APIResponse":
        """Return 422 Validation Error response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.UNPROCESSABLE_ENTITY,
            errors=errors
        )
    
    @classmethod
    def internal_error(
        cls, 
        message: str = ErrorMessage.INTERNAL_ERROR
    ) -> "APIResponse":
        """Return 500 Internal Server Error response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.INTERNAL_SERVER_ERROR
        )
    
    @classmethod
    def service_unavailable(
        cls, 
        message: str = ErrorMessage.SERVICE_UNAVAILABLE
    ) -> "APIResponse":
        """Return 503 Service Unavailable response"""
        return cls(
            success=False,
            message=message,
            status_code=StatusCode.SERVICE_UNAVAILABLE
        )


# =============================================================================
# Exception Handler Helper
# =============================================================================

def handle_exception(e: Exception, default_message: str = ErrorMessage.INTERNAL_ERROR) -> APIResponse:
    """
    Central exception handler for try-catch blocks
    
    Usage:
        try:
            # your code
        except Exception as e:
            return handle_exception(e)
    """
    import logging
    logger = logging.getLogger(__name__)
    logger.error(f"Exception occurred: {str(e)}", exc_info=True)
    
    return APIResponse.internal_error(message=default_message)


# =============================================================================
# Auth Exception Classes (for HTTPException replacement)
# =============================================================================

from fastapi import HTTPException

class AuthenticationError(HTTPException):
    """401 Authentication Error"""
    def __init__(self, message: str = ErrorMessage.INVALID_CREDENTIALS):
        super().__init__(
            status_code=StatusCode.UNAUTHORIZED,
            detail=message
        )

class AuthorizationError(HTTPException):
    """403 Authorization Error"""
    def __init__(self, message: str = ErrorMessage.ACCESS_DENIED):
        super().__init__(
            status_code=StatusCode.FORBIDDEN,
            detail=message
        )

class NotFoundError(HTTPException):
    """404 Not Found Error"""
    def __init__(self, message: str = ErrorMessage.RESOURCE_NOT_FOUND):
        super().__init__(
            status_code=StatusCode.NOT_FOUND,
            detail=message
        )

class ValidationError(HTTPException):
    """400 Validation Error"""
    def __init__(self, message: str = ErrorMessage.INVALID_INPUT):
        super().__init__(
            status_code=StatusCode.BAD_REQUEST,
            detail=message
        )

class ConflictError(HTTPException):
    """409 Conflict Error"""
    def __init__(self, message: str = ErrorMessage.DUPLICATE_ENTRY):
        super().__init__(
            status_code=StatusCode.CONFLICT,
            detail=message
        )

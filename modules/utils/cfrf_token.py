"""
CSRF Token Management Utility
Handles generation, signing, and verification of CSRF tokens for protection against
Cross-Site Request Forgery attacks.
"""
import hmac
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import HTTPException, status, Request, Header
from core.config import settings
from dependencies.logger import Logger

logger = Logger(name="CSRFToken", level="INFO")

# Default CSRF token expiration: 1 hour
CSRF_TOKEN_EXPIRATION_HOURS = int(settings.CSRF_TOKEN_EXPIRATION_HOURS)



def generate_csrf_token() -> str:
    """
    Generate a cryptographically secure random CSRF token.
    
    Returns:
        A URL-safe base64-encoded random token string
    """
    return secrets.token_urlsafe(32)


def sign_csrf_token(token: str, timestamp: Optional[datetime] = None) -> str:
    """
    Sign a CSRF token with HMAC using the application secret key.
    
    Args:
        token: The CSRF token to sign
        timestamp: Optional timestamp for expiration (defaults to current time)
        
    Returns:
        A signed token in the format: token.timestamp.signature
    """
    if timestamp is None:
        timestamp = datetime.now(timezone.utc)
    elif timestamp.tzinfo is None:
        # If naive datetime, assume UTC
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    
    timestamp_str = str(int(timestamp.timestamp()))
    message = f"{token}.{timestamp_str}".encode('utf-8')
    
    signature = hmac.new(
        settings.SECRET_KEY.encode('utf-8'),
        message,
        hashlib.sha256
    ).hexdigest()
    
    return f"{token}.{timestamp_str}.{signature}"


def verify_csrf_token(signed_token: str, max_age_hours: Optional[int] = None) -> bool:
    """
    Verify a signed CSRF token and check if it hasn't expired.
    
    Args:
        signed_token: The signed token in format: token.timestamp.signature
        max_age_hours: Maximum age in hours (defaults to CSRF_TOKEN_EXPIRATION_HOURS)
        
    Returns:
        True if token is valid and not expired, False otherwise
    """
    if not signed_token:
        logger.warning("Empty CSRF token provided")
        return False
    
    if max_age_hours is None:
        max_age_hours = CSRF_TOKEN_EXPIRATION_HOURS
    
    try:
        parts = signed_token.split('.')
        if len(parts) != 3:
            logger.warning(f"Invalid CSRF token format: expected 3 parts, got {len(parts)}")
            return False
        
        token, timestamp_str, signature = parts
        
        # Verify signature
        message = f"{token}.{timestamp_str}".encode('utf-8')
        expected_signature = hmac.new(
            settings.SECRET_KEY.encode('utf-8'),
            message,
            hashlib.sha256
        ).hexdigest()
        
        if not hmac.compare_digest(signature, expected_signature):
            logger.warning("CSRF token signature mismatch")
            return False
        
        # Check expiration
        try:
            timestamp_int = int(timestamp_str)
            # Use timezone-aware datetime
            timestamp = datetime.fromtimestamp(timestamp_int, tz=timezone.utc)
            current_time = datetime.now(timezone.utc)
            age = current_time - timestamp
            
            # Log for debugging (only log if there's an issue to avoid spam)
            if age.total_seconds() < 0 or age > timedelta(hours=max_age_hours):
                logger.info(f"CSRF token check: timestamp={timestamp}, current={current_time}, age={age}, max_age={max_age_hours}h")
            
            # Check if token is from the future (clock skew protection - allow 5 minutes)
            if age < timedelta(seconds=-300):
                logger.warning(f"CSRF token timestamp is in the future: age={age}")
                return False
            
            # Check if token is expired
            if age > timedelta(hours=max_age_hours):
                logger.warning(f"CSRF token expired: age={age}, max_age={max_age_hours}h")
                return False
                
        except (ValueError, OSError) as e:
            logger.warning(f"Error parsing timestamp '{timestamp_str}': {e}")
            return False
        
        return True
        
    except (ValueError, TypeError) as e:
        logger.warning(f"Error verifying CSRF token: {e}")
        return False


def create_csrf_token() -> str:
    """
    Create a new signed CSRF token ready for use.
    
    Returns:
        A signed CSRF token string
    """
    token = generate_csrf_token()
    return sign_csrf_token(token)


def validate_csrf_token(
    provided_token: Optional[str],
    raise_exception: bool = True
) -> bool:
    """
    Validate a CSRF token and optionally raise an exception on failure.
    
    Args:
        provided_token: The CSRF token to validate
        raise_exception: If True, raise HTTPException on validation failure
        
    Returns:
        True if token is valid, False otherwise (or raises exception)
        
    Raises:
        HTTPException: If raise_exception is True and token is invalid
    """
    if not provided_token:
        if raise_exception:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF token is required"
            )
        return False
    
    is_valid = verify_csrf_token(provided_token)
    
    if not is_valid:
        if raise_exception:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or expired CSRF token"
            )
        return False
    
    return True


async def verify_csrf_dependency(
    request: Request,
    x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token")
) -> bool:
    """
    FastAPI dependency for CSRF token validation.
    Extracts token from header and validates it.
    
    Args:
        request: FastAPI request object
        x_csrf_token: CSRF token from X-CSRF-Token header
        
    Returns:
        True if token is valid
        
    Raises:
        HTTPException: If token is missing or invalid
    """
    # Try header first, then check request headers as fallback
    token = x_csrf_token or request.headers.get("X-CSRF-Token")
    validate_csrf_token(token, raise_exception=True)
    return True

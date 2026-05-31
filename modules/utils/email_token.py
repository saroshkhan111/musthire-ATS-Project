"""
JWT token utilities for email-based operations.
Handles token creation and verification for interview responses.
"""

from jose import jwt, JWTError
from datetime import datetime, timedelta
from typing import Optional
from core.config import settings
from dependencies.logger import Logger

logger = Logger(name="EmailToken", level="INFO")
SECRET_KEY = settings.SECRET_KEY
ALGORITHM = "HS256"


def create_email_verification_token(data: dict, redirect_url: Optional[str] = None, expires_delta: timedelta = timedelta(hours=1)):
    """Create JWT token for email verification."""
    to_encode = data.copy()
    if redirect_url:
        to_encode.update({"redirect_url": redirect_url})
    to_encode.update({"exp": datetime.utcnow() + expires_delta})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_email_verification_token(token: str):
    """Verify email verification token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        logger.info(f"Email verification token verified: {payload}")
        return payload
    except JWTError:
        logger.error("Email verification token verification failed")
        return None


def create_password_reset_token(data: dict, expires_delta: timedelta = timedelta(hours=1)):
    """Create JWT token for password reset."""
    to_encode = data.copy()
    to_encode.update({"exp": datetime.utcnow() + expires_delta})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_password_reset_token(token: str):
    """Verify password reset token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        logger.info("Password reset token verified")
        return payload
    except JWTError:
        logger.error("Password reset token verification failed")
        return None


def create_interview_response_token(interview_id: str, action: str, expires_delta: timedelta = timedelta(hours=24)):
    """Create JWT token for interview accept/decline links (24h expiration)."""
    to_encode = {"interview_id": interview_id, "action": action, "type": "interview_response"}
    to_encode.update({"exp": datetime.utcnow() + expires_delta})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_interview_response_token(token: str):
    """Verify interview response token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "interview_response":
            logger.warning("Invalid token type for interview response")
            return None
        logger.info(f"Interview response token verified: interview_id={payload.get('interview_id')}, action={payload.get('action')}")
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("Interview response token has expired")
        return None
    except JWTError as e:
        logger.error(f"Interview response token verification failed: {e}")
        return None



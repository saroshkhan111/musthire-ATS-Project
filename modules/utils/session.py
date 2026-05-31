"""
Session Management Utility
Handles idle timeout for session expiration.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import HTTPException, status
from dependencies.logger import Logger
from core.config import settings

logger = Logger(name="Session", level="INFO")

env_name = (settings.ENV or "").lower()
IDLE_TIMEOUT_MINUTES = 120 if env_name == "dev" else 75

def get_idle_timeout() -> timedelta:
    """
    Get idle timeout duration.
    
    Returns:
        timedelta for idle timeout
    """
    return timedelta(minutes=IDLE_TIMEOUT_MINUTES)

def check_session_validity(
    token_issued_at: datetime,
    last_activity: Optional[datetime],
    current_time: Optional[datetime] = None
) -> tuple[bool, Optional[str], bool]:
    """
    Check if session is still valid based on idle timeout only.
    If user is active (not idle), session remains valid.
    If user is idle beyond timeout, session expires.
    
    Args:
        token_issued_at: When the token was issued (iat from JWT)
        last_activity: Last activity timestamp (from token payload)
        current_time: Current time (defaults to datetime.utcnow())
        
    Returns:
        Tuple of (is_valid, error_message, is_idle_timeout)
        - is_valid: True if session is valid, False otherwise
        - error_message: Error message if invalid, None if valid
        - is_idle_timeout: True if session expired due to idle timeout, False otherwise
    """
    if current_time is None:
        current_time = datetime.now(timezone.utc)
    
    # Use last_activity if available, otherwise use token_issued_at
    activity_time = last_activity if last_activity else token_issued_at
    
    # Check idle timeout
    idle_timeout = get_idle_timeout()
    time_since_activity = current_time - activity_time
    timeout_minutes = idle_timeout.total_seconds() / 60
    elapsed_minutes = time_since_activity.total_seconds() / 60
    
    # Always log timeout check details for debugging
    logger.info(
        f"Session validity check - Activity time: {activity_time}, "
        f"Current: {current_time}, Elapsed: {elapsed_minutes:.2f} min, "
        f"Timeout: {timeout_minutes} min, Is expired: {time_since_activity >= idle_timeout}"
    )
    
    # Check if session has expired due to idle timeout (>= to expire exactly at timeout)
    if time_since_activity >= idle_timeout:
        # Log logout due to idle timeout
        logger.warning(
            f"User logged out due to idle timeout - "
            f"Idle time: {elapsed_minutes:.1f} minutes, "
            f"Timeout threshold: {timeout_minutes} minutes"
        )
        error_msg = f"Your session has expired due to inactivity. You have been logged out for security. Please login again."
        return False, error_msg, True
    
    # Session is valid (user is active)
    return True, None, False
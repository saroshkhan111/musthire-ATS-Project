from jose import JWTError, jwt
from fastapi import HTTPException, status
from datetime import datetime, timedelta, timezone
from core.config import settings
from core.schemas import TokenData
from modules.auth.schemas.request import EnumRole
from dependencies.logger import Logger

logger = Logger(name="Security", level="INFO")


def verify_token(token: str) -> TokenData:
    """
    Verify JWT token and return token data.
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        # Decode the JWT token
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )

        email: str = payload.get("email")
        user_id: str = payload.get("id")
        username: str = payload.get("username")
        user_type: str = payload.get("role")
        is_active: str = str(payload.get("is_active", False))

        # Permissions are no longer stored in the token (removed to reduce token size).
        # They are fetched fresh from the DB in get_current_user() on each request.
        permissions = []

        if email is None or user_id is None:
            logger.warning(f"Token missing required fields: email={email}, user_id={user_id}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token missing required fields",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Check session validity (idle timeout only)
        from modules.utils.session import check_session_validity
        
        # Get timestamps from token
        iat = payload.get("iat")
        last_activity = payload.get("last_activity")
        
        if iat:
            # Convert iat (Unix timestamp) to timezone-aware datetime
            if isinstance(iat, (int, float)):
                token_issued_at = datetime.fromtimestamp(iat, tz=timezone.utc)
            else:
                token_issued_at = iat
        else:
            # Fallback: use exp - max expiration time
            exp = payload.get("exp")
            if isinstance(exp, (int, float)):
                token_issued_at = datetime.fromtimestamp(exp, tz=timezone.utc) - timedelta(hours=3)
            else:
                token_issued_at = datetime.now(timezone.utc)
        
        if last_activity:
            if isinstance(last_activity, (int, float)):
                last_activity_dt = datetime.fromtimestamp(last_activity, tz=timezone.utc)
            else:
                last_activity_dt = last_activity
        else:
            last_activity_dt = None
        
        # Debug logging for session timeout
        if last_activity_dt:
            time_diff = (datetime.now(timezone.utc) - last_activity_dt).total_seconds() / 60
            logger.info(f"Session check - last_activity: {last_activity_dt}, time since activity: {time_diff:.2f} minutes")
        
        # Check session validity (idle timeout only)
        is_valid, error_message, is_idle_timeout = check_session_validity(
            token_issued_at=token_issued_at,
            last_activity=last_activity_dt
        )
        
        if not is_valid:
            # Log logout event - check if it's due to idle timeout
            if is_idle_timeout:
                logger.warning(f"User logged out due to idle timeout - User: {email} (ID: {user_id})")
            else:
                logger.warning(f"Session expired for user: {email} (ID: {user_id}) - {error_message}")
            
            # Add custom headers to indicate idle timeout for frontend
            headers = {"WWW-Authenticate": "Bearer"}
            if is_idle_timeout:
                headers["X-Session-Timeout"] = "idle"
                headers["X-Logout-Reason"] = "idle_timeout"
            
            # Create exception with custom detail that includes timeout flag
            exception_detail = {
                "message": error_message or "Session expired. Please login again.",
                "session_timeout": is_idle_timeout,
                "logout_required": True
            }
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=exception_detail,
                headers=headers,
            )

        # Create TokenData object
        token_data = TokenData(
            email=email,
            user_id=str(user_id),
            username=username,
            user_type=user_type,
            is_active=is_active,
            permissions=permissions,
        )

        logger.info(f"Token verified successfully for user: {email}")
        return token_data

    except HTTPException:
        # Re-raise HTTPException (like session timeout) as-is
        raise
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired. Please login again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except JWTError as e:
        logger.warning(f"JWT decode error: {e}")
        raise credentials_exception
    except Exception as e:
        logger.error(f"Unexpected error during token verification: {e}")
        raise credentials_exception


async def verify_hr_invitaion_token(token: str):
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError as e:
        logger.warning(f"JWT decode error: {e}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except Exception as e:
        logger.error(f"Unexpected error during token verification: {e}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
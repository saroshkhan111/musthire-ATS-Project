
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from jose import jwt, JWTError

from fastapi import HTTPException, status
from passlib.context import CryptContext
from core.config import Settings


class TokenManager:
    """
    Token and password management utility class.
    Provides JWT token creation/verification and password hashing functionality.
    """
    
    def __init__(self):
        self.settings = Settings()
        self.pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    
    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """
        Create a JWT access token with the provided data.
        
        Args:
            data: Dictionary containing the payload data to encode
            expires_delta: Optional custom expiration time
            
        Returns:
            Encoded JWT token as string
        """
        # Strip permissions from token payload to keep token size small.
        # Permissions are fetched fresh from the DB on each request in get_current_user().
        to_encode = {k: v for k, v in data.items() if k != 'permissions'}
        
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(days=self.settings.ACCESS_TOKEN_EXPIRE_DAYS)
        
        # Set last_activity to current time when creating token
        # Use timezone-aware datetime to avoid timezone conversion issues
        current_time = datetime.now(timezone.utc)
        # Convert datetime to Unix timestamp for JWT encoding
        current_timestamp = int(current_time.timestamp())
        expire_timestamp = int(expire.timestamp())
        to_encode.update({
            "exp": expire_timestamp, 
            "type": "access",
            "iat": current_timestamp,  # Issued at time
            "last_activity": current_timestamp  # Last activity time (for idle timeout)
        })
        
        encoded_jwt = jwt.encode(
            to_encode, 
            self.settings.SECRET_KEY, 
            algorithm=self.settings.ALGORITHM
        )
        
        return encoded_jwt

    def create_refresh_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """
        Create a JWT refresh token with the provided data.
        
        Args:
            data: Dictionary containing the payload data to encode
            expires_delta: Optional custom expiration time
            
        Returns:
            Encoded JWT refresh token as string
        """
        # Strip permissions from token payload to keep token size small.
        # Permissions are fetched fresh from the DB on each request in get_current_user().
        to_encode = {k: v for k, v in data.items() if k != 'permissions'}
        
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(days=self.settings.REFRESH_TOKEN_EXPIRE_DAYS)
        
        # Use timezone-aware datetime to avoid timezone conversion issues
        current_time = datetime.now(timezone.utc)
        # Convert datetime to Unix timestamp for JWT encoding
        current_timestamp = int(current_time.timestamp())
        expire_timestamp = int(expire.timestamp())
        to_encode.update({
            "exp": expire_timestamp, 
            "type": "refresh",
            "iat": current_timestamp,
            "last_activity": current_timestamp
        })
        
        encoded_jwt = jwt.encode(
            to_encode, 
            self.settings.SECRET_KEY, 
            algorithm=self.settings.ALGORITHM
        )
        
        return encoded_jwt

    def verify_token(self, token: str, token_type: str = "access") -> Dict[str, Any]:
        """
        Verify and decode a JWT token.
        
        Args:
            token: JWT token string to verify
            token_type: Expected token type ("access" or "refresh")
            
        Returns:
            Decoded token payload as dictionary
            
        Raises:
            HTTPException: If token is invalid, expired, or wrong type
        """
        try:
            payload = jwt.decode(
                token, 
                self.settings.SECRET_KEY, 
                algorithms=[self.settings.ALGORITHM]
            )
            
            # Check if token type matches expected type
            if payload.get("type") != token_type:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Invalid token type. Expected {token_type}",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            
            return payload
            
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

    def create_tokens(self, user_data: Dict[str, Any]) -> Dict[str, str]:
        """
        Create both access and refresh tokens for a user.
        
        Args:
            user_data: User information to include in tokens
            
        Returns:
            Dictionary containing both access_token and refresh_token
        """
        access_token = self.create_access_token(data=user_data)
        refresh_token = self.create_refresh_token(data=user_data)
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token
        }

    def hash_password(self, password: str) -> str:
        """
        Hash a password using bcrypt.
        
        Args:
            password: The plain text password to hash
            
        Returns:
            The hashed password as a string
        """
        return self.pwd_context.hash(password)

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """
        Verify a password against its hash.
        
        Args:
            plain_password: The plain text password to verify
            hashed_password: The hashed password to verify against
            
        Returns:
            True if the password matches, False otherwise
        """
        return self.pwd_context.verify(plain_password, hashed_password)

    def refresh_token(self, refresh_token: str) -> Dict[str, str]:
        payload = self.verify_token(refresh_token, "refresh")
        user_data = {
            "email": payload.get("email"),
            "id": payload.get("id"),
            "username": payload.get("username"),
            "role": payload.get("role"),
        }
        return self.create_tokens(user_data)
    
    def refresh_access_token_with_activity(self, token: str) -> str:
        """
        Refresh an access token by updating the last_activity timestamp.
        This is used to keep the session alive on each request.
        
        Args:
            token: Current access token
            
        Returns:
            New access token with updated last_activity
        """
        try:
            # Decode the token without verification to get the payload
            payload = jwt.decode(
                token,
                self.settings.SECRET_KEY,
                algorithms=[self.settings.ALGORITHM],
                options={"verify_exp": False}  # Don't verify expiration, we'll check it separately
            )
            
            # Update last_activity to current time
            # Use timezone-aware datetime to avoid timezone conversion issues
            current_time = datetime.now(timezone.utc)
            current_timestamp = int(current_time.timestamp())
            payload["last_activity"] = current_timestamp
            
            # Keep the original expiration time (already a timestamp)
            if "exp" not in payload:
                expire_time = datetime.now(timezone.utc) + timedelta(days=self.settings.ACCESS_TOKEN_EXPIRE_DAYS)
                payload["exp"] = int(expire_time.timestamp())
            
            # Encode the new token
            new_token = jwt.encode(
                payload,
                self.settings.SECRET_KEY,
                algorithm=self.settings.ALGORITHM
            )
            
            return new_token
        except Exception:
            # If token refresh fails, return None (caller should handle)
            return None
    
# Create a singleton instance that can be imported and used anywhere
token_manager = TokenManager()

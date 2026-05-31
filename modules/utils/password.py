import bcrypt
from fastapi import HTTPException, status

def validate_password(password: str, min_length: int = 8) -> None:
    """
    Validate password meets minimum requirements.
    
    Args:
        password: The password to validate
        min_length: Minimum required length (default: 8)
        
    Raises:
        HTTPException: If password doesn't meet requirements
    """
    if not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is required"
        )
    
    if len(password) < min_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must be at least {min_length} characters long"
        )

def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    hashed_password = bcrypt.hashpw(plain_password.encode('utf-8'), salt)
    return hashed_password.decode('utf-8')

def verify_password(password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8'))

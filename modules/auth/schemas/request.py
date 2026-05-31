from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, Literal
from enum import Enum
from fastapi import UploadFile
from fastapi import HTTPException

class EnumRole(str, Enum):
    ADMIN = "admin"
    CANDIDATE = "candidate"
    HR = "hr"
    MANAGER = "manager"

class LoginRequest(BaseModel):
    email: str
    password: str




class RegisterUserRequest(BaseModel):
    email: EmailStr  # validates email format automatically
    password: str = Field(..., min_length=8)
    username: str = Field(..., min_length=2, max_length=50)
    role: EnumRole=EnumRole.CANDIDATE
    is_active: bool = True
    redirect_url: str
    is_profile_complete: bool = False

    @field_validator("role")
    @classmethod
    def validate_role(cls, v):
        allowed = {EnumRole.CANDIDATE}
        if v not in allowed:
            # raise ValueError(f"You are not allowed to register for {v.name} role.")
            raise HTTPException(status_code=422, detail=f"You are not allowed to register for {v.name} role.")
        return v


class GoogleLoginRequest(BaseModel):
    """Body for POST /auth/google. Frontend sends the Google id_token from Sign in with Google."""
    id_token: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Google ID token from frontend Sign in with Google",
    )


class UpdateUserRequest(BaseModel):
    username: Optional[str] = None
    role: Optional[EnumRole] = None


class EmailRequest(BaseModel):
    email: str


class ResendEmailRequest(BaseModel):
    email: str
    type: str


class CreateUserRequest(BaseModel):
    username: str
    email: str
    password: str
    role: EnumRole
    is_active: bool
    is_email_verified: bool
    is_profile_complete: bool
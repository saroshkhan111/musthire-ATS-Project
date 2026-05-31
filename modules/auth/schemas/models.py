from pydantic import BaseModel
from typing import Optional
from modules.auth.schemas.request import EnumRole

class User(BaseModel):
    email: str
    username: str
    password: str
    role: str
    is_active: bool=True
    is_profile_complete:bool=False
    role_id: int  # <- Add this

    
class UpdateUserRequest(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    role: Optional[EnumRole] = None
    is_active: Optional[bool] = None
    is_profile_complete: Optional[bool] = None
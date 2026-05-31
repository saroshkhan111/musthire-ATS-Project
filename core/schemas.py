from typing import Dict, Optional, Any,List
from dataclasses import dataclass
from modules.auth.schemas.request import EnumRole
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from fastapi.encoders import jsonable_encoder

class TokenData(BaseModel):
    email: str
    user_id: str
    username: str
    user_type: str
    is_active: str = "False"
    permissions: List[str] = []

class Response(JSONResponse):
    def __init__(
        self,
        data: Any = None,
        status_code: int = 200,
        success: bool = True,
        message: str = "",
    ) -> None:
        self.success = success
        self.message = message
        self.data = data
        self.status_code = status_code

        standard_content = {
            "success": success,
            "message": message if message else "",
            "status_code": status_code,
            "data": jsonable_encoder(data),
        }
        super().__init__(standard_content, status_code)


@dataclass
class ServiceResult(Response):
    def __init__(self,  success: bool, message: str, data: Any = None,status_code: int = 200):
        super().__init__(data=data, success=success, status_code=status_code, message=message)

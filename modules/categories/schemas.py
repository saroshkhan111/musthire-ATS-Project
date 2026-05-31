from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field
from pydantic import BaseModel
from typing import Optional
from datetime import datetime



# =================job categories======================

class CreateCategoryRequest(BaseModel):
    name: str
    description: Optional[str] = None



# =================================================================

class UpdateCategoryRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None



class CategoryData(BaseModel):
    id: str
    slug: str
    name: str
    description: Optional[str] = None


class CategoryResponse(BaseModel):
    success: bool
    message: str
    data: CategoryData

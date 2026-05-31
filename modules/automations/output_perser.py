from typing import List, Optional, Any
from pydantic import EmailStr, BaseModel
from enum import Enum
from typing_extensions import Annotated, TypedDict
from pydantic import Field

class CandidateJoiningAvailability(str, Enum):
    IMMEDIATELY = "immediately"
    ONE_WEEK = "1 week"
    TWO_WEEKS = "2 weeks"
    ONE_MONTH = "1 month"
    MORE_THAN_ONE_MONTH = "more than 1 month"

class CandidateBase(TypedDict):
    first_name:str= Optional[Annotated[str, Field(description="candidate's first name")]]
    last_name:str= Optional[Annotated[str, Field(description="candidate's last name")]]
    email:str= Optional[Annotated[str, Field(description="candidate's email")]]
    phone:Optional[str]= Optional[Annotated[str, Field(description="candidate's phone number")]]
    address:Optional[str]= Optional[Annotated[str, Field(description="candidate's address")]]
    current_position:Optional[str]= Optional[Annotated[str, Field(description="candidate's current position")]]
    years_experience:Optional[int]= Optional[Annotated[int, Field(description="candidate's years of experience")]]
    stack:Optional[str]= Optional[Annotated[str, Field(description="candidate's stack")]]
    skills:Optional[list[str]]= Optional[Annotated[list[str], Field(description="candidate's skills")]]
    linkedin_url:Optional[str]= Optional[Annotated[str, Field(description="candidate's linkedin url")]]
    summery:Optional[str]= Optional[Annotated[str, Field(description="candidate's summery")]]
    last_education:Optional[List[str]]= Optional[Annotated[List[str], Field(description="candidate's last education")]]
    resume_url:Optional[str]= Optional[Annotated[str, Field(description="candidate's resume url")]]
    meta_data:Optional[str]= Optional[Annotated[str, Field(description="JSON string containing all information about candidate with summerize profile")]]
    
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.schemas import Named, Page
from backend.app.teaching.schemas import Input, RecordId

TeachingRole = Literal["lead", "assistant"]


class FacultyCreate(Input):
    department_id: RecordId
    staff_number: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=180)

    @field_validator("staff_number")
    @classmethod
    def normalize_number(cls, value: str) -> str:
        normalized = value.upper()
        if len(normalized) > 32 or not all(
            char.isascii() and (char.isalnum() or char in "._- /") for char in normalized
        ):
            raise ValueError("Use letters, numbers or . _ - / in the staff number")
        return normalized


class FacultyChange(Input):
    version: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=180)
    active: bool


class FacultyView(Named):
    model_config = ConfigDict(from_attributes=True)

    department_id: str
    staff_number: str
    active: bool
    version: int


class AllocationInput(Input):
    faculty_id: RecordId
    role: TeachingRole
    starts_on: date
    ends_on: date


class AllocationChange(Input):
    version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=600)


class EndAllocation(AllocationChange):
    ends_on: date


class AllocationView(BaseModel):
    id: str
    faculty_id: str
    staff_number: str
    faculty_name: str
    role: TeachingRole
    starts_on: date
    ends_on: date
    version: int
    cancelled_at: str | None


class AllocationPage(Page[AllocationView]):
    term_starts_on: date
    term_ends_on: date

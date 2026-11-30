from pydantic import BaseModel, Field

from backend.app.core.schemas import Named, Page
from backend.app.teaching.schemas import Input, RecordId


class SectionChoice(Named):
    available_seats: int | None


class ChangeInput(Input):
    source_section_id: RecordId | None
    source_movement_id: RecordId | None
    target_section_id: RecordId
    readmission_id: RecordId | None = None
    reason: str = Field(min_length=1, max_length=600)


class CloseInput(Input):
    version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=600)


class SectionChangeView(BaseModel):
    id: str
    source: Named | None
    target: Named
    readmission_id: str | None
    reason: str
    status: str
    version: int
    submitted_at: str
    applied_at: str | None
    closed_at: str | None
    closure_reason: str | None


class PlacementsView(Page[SectionChangeView]):
    name: str
    registration_number: str
    current_section: Named | None
    current_movement_id: str | None
    available_readmission_id: str | None
    held_reason: str | None
    can_request: bool


class SectionPlacementReview(BaseModel):
    student_id: str
    registration_number: str
    source_name: str | None
    target_name: str
    readmission_id: str | None
    reason: str

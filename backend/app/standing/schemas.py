from typing import Literal

from pydantic import BaseModel, Field

from backend.app.core.schemas import Page
from backend.app.teaching.schemas import Input

Standing = Literal["active", "detained", "suspended", "absconded", "discontinued", "expired", "graduated"]
StandingAction = Literal[
    "detain", "suspend", "reinstate", "record_absconded", "discontinue", "expire", "readmit"
]


class ChangeInput(Input):
    current_version: int = Field(ge=0)
    action: StandingAction
    reason: str = Field(min_length=1, max_length=600)


class ApplyInput(Input):
    version: int = Field(ge=1)


class StandingChangeView(BaseModel):
    id: str
    action: StandingAction
    previous_status: Standing
    target_status: Standing
    reason: str
    status: str
    version: int
    submitted_at: str
    applied_at: str | None


class StandingView(Page[StandingChangeView]):
    student_id: str
    name: str
    registration_number: str
    current_status: Standing
    current_version: int
    available_actions: list[StandingAction]


class StandingReview(BaseModel):
    student_id: str
    registration_number: str
    previous_status: Standing
    target_status: Standing
    reason: str

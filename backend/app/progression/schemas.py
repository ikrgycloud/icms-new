from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.academics.capacity import SeatAvailability
from backend.app.core.schemas import Page
from backend.app.teaching.schemas import Input, RecordId, StudentChoice

Outcome = Literal["eligible", "held", "exception"]


class PolicyInput(Input):
    version: int = Field(ge=0)
    minimum_credits: Decimal = Field(ge=0, max_digits=8, decimal_places=2)
    credit_window: Literal["term", "cumulative"]
    maximum_backlogs: int = Field(ge=0, le=5000)
    minimum_result_percent: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    require_attendance: bool = False
    allow_exceptions: bool = False

    @field_validator("minimum_credits", "minimum_result_percent")
    @classmethod
    def normalize(cls, value: Decimal | None) -> Decimal | None:
        return value.quantize(Decimal("0.01")) if value is not None else None


class PolicyView(PolicyInput):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class ExceptionInput(Input):
    student_id: RecordId
    reason: str = Field(min_length=1, max_length=600)


class PreviewInput(Input):
    target_section_id: RecordId
    exceptions: list[ExceptionInput] = Field(default_factory=list, max_length=2000)

    @field_validator("exceptions")
    @classmethod
    def unique_students(cls, items: list[ExceptionInput]) -> list[ExceptionInput]:
        if len({item.student_id for item in items}) != len(items):
            raise ValueError("Provide one exception reason per student")
        return items


class SubmitInput(PreviewInput):
    preview_token: str = Field(pattern=r"^[0-9a-f]{64}$")


class DecisionVersion(Input):
    version: int = Field(ge=1)


class ReversalInput(DecisionVersion):
    reason: str = Field(min_length=1, max_length=600)


class Candidate(StudentChoice):
    outcome: Outcome
    credits: Decimal
    backlogs: list[str]
    reasons: list[str]
    exception_reason: str | None = None


class Counters(BaseModel):
    eligible: int
    held: int
    exception: int


class PreviewView(Page[Candidate]):
    policy: PolicyView
    summary: Counters
    preview_token: str
    transition: Literal["semester", "year"]
    destination_capacity: SeatAvailability


class ReviewSummary(BaseModel):
    id: str
    status: str
    version: int
    reason: str
    applied_at: str | None


class RolloverView(BaseModel):
    id: str
    source_section_id: str
    target_section_id: str
    source_name: str
    target_name: str
    transition: Literal["semester", "year"]
    status: str
    version: int
    applied_at: str | None
    submitted_at: str
    summary: Counters
    policy: PolicyView
    reversal: ReviewSummary | None


class RolloverRow(Candidate):
    placement: Literal["held", "pending", "at_destination", "moved_on", "reversed"]


class RolloverReport(Page[RolloverRow]):
    rollover: RolloverView


class ApprovalRollover(BaseModel):
    rollover_id: str
    source_name: str
    target_name: str
    student_count: int
    reversal_reason: str | None


class PlacementHistory(BaseModel):
    rollover_id: str | None
    section_change_id: str | None = None
    source_name: str
    target_name: str
    moved_at: str
    reversed_at: str | None

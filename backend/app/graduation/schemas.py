from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.schemas import Named, Page
from backend.app.teaching.schemas import Input, RecordId


class PolicyInput(Input):
    version: int = Field(ge=0)
    curriculum_id: RecordId
    credential: str = Field(min_length=1, max_length=160)
    minimum_credits: Decimal = Field(gt=0, max_digits=8, decimal_places=2)

    @field_validator("minimum_credits")
    @classmethod
    def normalize_credits(cls, value: Decimal) -> Decimal:
        return value.quantize(Decimal("0.01"))


class PolicyView(PolicyInput):
    model_config = ConfigDict(from_attributes=True)


class CreditEvidence(BaseModel):
    course_id: str
    code: str
    name: str
    earned_credits: Decimal
    result_batch_id: str
    equivalent_course_id: str | None = None
    equivalent_course_code: str | None = None


class ElectiveCompletion(BaseModel):
    id: str
    name: str
    minimum_passes: int
    published_passes: int


class Eligibility(BaseModel):
    eligible: bool
    standing: str
    earned_credits: Decimal
    missing_required_codes: list[str]
    reasons: list[str]
    courses: list[CreditEvidence]
    elective_baskets: list[ElectiveCompletion] = Field(default_factory=list)


class GraduationInput(Input):
    policy_version: int = Field(ge=1)
    award_date: date


class GraduationView(BaseModel):
    id: str
    credential: str
    curriculum_id: str
    award_date: date
    earned_credits: Decimal
    minimum_credits: Decimal
    policy_version: int
    courses: list[CreditEvidence]
    elective_baskets: list[ElectiveCompletion] = Field(default_factory=list)
    status: str
    version: int
    submitted_at: str
    awarded_at: str | None


class StudentGraduation(Page[GraduationView]):
    name: str
    registration_number: str
    regulation: Named | None
    policy: PolicyView | None
    eligibility: Eligibility | None
    active_request: bool


class GraduationReview(BaseModel):
    student_id: str
    registration_number: str
    credential: str
    award_date: date
    earned_credits: Decimal
    minimum_credits: Decimal

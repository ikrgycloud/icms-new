from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from backend.app.assessments.schemas import PERCENT
from backend.app.core.schemas import Page
from backend.app.teaching.schemas import Input, RecordId, StudentChoice

Percentage = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Outcome = Literal["passed", "failed", "incomplete"]


class Component(Input):
    assessment_id: RecordId
    weight: Percentage = Field(gt=0)

    @field_validator("weight")
    @classmethod
    def normalize_weight(cls, value: Decimal) -> Decimal:
        return value.quantize(PERCENT)


class CoursePolicy(Input):
    components: list[Component] = Field(min_length=1, max_length=20)
    pass_percent: Percentage
    absence_as_zero: bool = False

    @field_validator("pass_percent")
    @classmethod
    def normalize_threshold(cls, value: Decimal) -> Decimal:
        return value.quantize(PERCENT)

    @field_validator("components")
    @classmethod
    def check_weights(cls, value: list[Component]) -> list[Component]:
        if len({part.assessment_id for part in value}) != len(value):
            raise ValueError("Select each assessment once")
        if sum(part.weight for part in value) != 100:
            raise ValueError("Assessment weights must total 100%")
        return sorted(value, key=lambda part: part.assessment_id)


class CourseSubmit(CoursePolicy):
    preview_token: str = Field(pattern=r"^[0-9a-f]{64}$")


class ResultRow(StudentChoice):
    percentage: Decimal | None
    outcome: Outcome
    credits: Decimal


class ResultSummary(BaseModel):
    students: int
    passed: int
    failed: int
    incomplete: int


class CoursePreview(Page[ResultRow]):
    preview_token: str
    summary: ResultSummary


class CourseBatchView(BaseModel):
    id: str
    offering_id: str
    revision: int
    status: str
    published_at: str | None
    approval_version: int
    course_code: str
    course_name: str
    policy: CoursePolicy


class CoursePublished(Page[ResultRow]):
    batch: CourseBatchView
    summary: ResultSummary
    component_titles: dict[str, str]


class CourseReviewView(BaseModel):
    batch_id: str
    offering_id: str
    course_code: str
    course_name: str
    roster_count: int

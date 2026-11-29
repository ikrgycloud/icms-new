from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.app.core.schemas import Page
from backend.app.teaching.schemas import Input, RecordId, StudentChoice

PERCENT = Decimal("0.01")
Points = Annotated[Decimal, Field(ge=0, max_digits=8, decimal_places=2)]
AssessmentStatus = Literal["draft", "in_review", "approved", "published"]
MarkStatus = Literal["unmarked", "scored", "absent"]


class GradeBand(Input):
    label: str = Field(min_length=1, max_length=24)
    minimum_percent: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    passing: bool

    @field_validator("minimum_percent")
    @classmethod
    def normalize_percent(cls, value: Decimal) -> Decimal:
        return value.quantize(PERCENT)


class AssessmentSetup(Input):
    title: str = Field(min_length=1, max_length=160)
    assessment_date: date
    max_points: Points = Field(gt=0)
    grade_bands: list[GradeBand] = Field(min_length=1, max_length=20)

    @field_validator("max_points")
    @classmethod
    def normalize_points(cls, value: Decimal) -> Decimal:
        return value.quantize(PERCENT)

    @field_validator("grade_bands")
    @classmethod
    def validate_grade_bands(cls, grades: list[GradeBand]) -> list[GradeBand]:
        cutoffs = {band.minimum_percent for band in grades}
        if Decimal(0) not in cutoffs or len(cutoffs) != len(grades):
            raise ValueError("Grade cutoffs must be distinct and include 0%")
        if len({band.label.casefold() for band in grades}) != len(grades):
            raise ValueError("Grade labels must be distinct")
        return sorted(grades, key=lambda band: band.minimum_percent, reverse=True)


class VersionInput(Input):
    version: int = Field(ge=1)


class AssessmentEdit(AssessmentSetup, VersionInput):
    pass


class MarkInput(Input):
    student_id: RecordId
    status: MarkStatus
    points: Points | None = None

    @model_validator(mode="after")
    def check_points(self) -> Self:
        if (self.status == "scored") != (self.points is not None):
            raise ValueError("Enter points for scored marks and leave points blank for other statuses")
        if self.points is not None:
            self.points = self.points.quantize(PERCENT)
        return self


class MarksInput(VersionInput):
    marks: list[MarkInput] = Field(min_length=1, max_length=200)

    @field_validator("marks")
    @classmethod
    def check_student_keys(cls, marks: list[MarkInput]) -> list[MarkInput]:
        if len({item.student_id for item in marks}) != len(marks):
            raise ValueError("Each student can appear once in a marks update")
        return marks


class AssessmentView(BaseModel):
    id: str
    offering_id: str
    title: str
    assessment_date: date
    max_points: Decimal
    grade_bands: list[GradeBand]
    roster_frozen: bool
    status: AssessmentStatus
    version: int
    published_at: str | None


class ReviewAttempt(BaseModel):
    id: str
    status: str
    stage: int
    current_stage: str
    submitted_at: str


class AssessmentDetail(AssessmentView):
    course_code: str
    course_name: str
    active: bool
    review: ReviewAttempt | None


class MarkView(StudentChoice):
    status: MarkStatus
    points: Decimal | None
    percentage: Decimal | None
    grade: str | None
    passing: bool | None


class MarksSummary(BaseModel):
    students: int
    unmarked: int
    absent: int
    passed: int
    failed: int


class MarksView(Page[MarkView]):
    version: int
    summary: MarksSummary


class AssessmentReviewView(BaseModel):
    assessment_id: str
    title: str
    course_code: str
    course_name: str
    submitted_version: int

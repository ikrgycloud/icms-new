from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.assessments.course_schemas import CourseReviewView
from backend.app.assessments.schemas import AssessmentReviewView
from backend.app.graduation.schemas import GraduationReview
from backend.app.placements.schemas import SectionPlacementReview
from backend.app.progression.schemas import ApprovalRollover
from backend.app.standing.schemas import StandingReview
from backend.app.timetable.schemas import CorrectionView


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class StageInput(Input):
    label: str = Field(min_length=1, max_length=80)
    role_id: str | None = Field(default=None, min_length=36, max_length=36)


class TemplateInput(Input):
    key: str = Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9-]*$")
    name: str = Field(min_length=1, max_length=160)
    expected_version: int = Field(ge=0)
    stages: list[StageInput] = Field(min_length=1, max_length=8)


class RequestInput(Input):
    institution_id: str = Field(min_length=36, max_length=36)
    template_key: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=1, max_length=160)


class DecisionInput(Input):
    action: Literal["approve", "reject", "return", "cancel"]
    reason: str = Field(min_length=1, max_length=600)
    version: int = Field(ge=1)


class TemplateView(BaseModel):
    id: str
    key: str
    name: str
    version: int
    stages: list[StageInput]


class ApprovalView(BaseModel):
    id: str
    title: str
    institution_id: str
    institution_name: str
    submitted_by: str
    submitted_at: str
    status: str
    version: int
    stage: int
    current_stage: str
    template: TemplateView


class DecisionView(BaseModel):
    actor_id: str
    role: str
    action: str
    reason: str
    stage: int
    occurred_at: str


class ApprovalDetail(ApprovalView):
    application_id: str | None
    attendance_correction: CorrectionView | None = None
    assessment_review: AssessmentReviewView | None = None
    course_review: CourseReviewView | None = None
    rollover_review: ApprovalRollover | None = None
    standing_review: StandingReview | None = None
    graduation_review: GraduationReview | None = None
    placement_review: SectionPlacementReview | None = None
    actions: list[Literal["approve", "reject", "return", "cancel"]]
    history: list[DecisionView]

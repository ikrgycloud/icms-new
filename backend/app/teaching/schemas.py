from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

RecordId = Annotated[str, Field(min_length=36, max_length=36)]


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class CourseSelection(Input):
    course_id: RecordId
    required: bool = True


class CurriculumInput(Input):
    regulation_id: RecordId
    title: str = Field(min_length=1, max_length=160)
    expected_version: int = Field(ge=0)
    courses: list[CourseSelection] = Field(min_length=1, max_length=200)


class OfferingInput(Input):
    section_id: RecordId
    curriculum_id: RecordId
    course_id: RecordId
    capacity: int = Field(ge=1, le=5000)


class OfferingChange(Input):
    version: int = Field(ge=1)
    capacity: int = Field(ge=1, le=5000)
    registration_open: bool


class RegistrationChange(Input):
    registered: bool


class CourseView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    course_id: str
    code: str
    name: str
    credits: Decimal
    required: bool


class CurriculumView(BaseModel):
    id: str
    regulation_id: str
    title: str
    version: int
    published_at: str
    courses: list[CourseView]


class OfferingView(BaseModel):
    id: str
    section_id: str
    curriculum_id: str
    course: CourseView
    capacity: int
    registered_count: int
    registration_open: bool
    version: int


class StudentChoice(BaseModel):
    id: str
    name: str
    registration_number: str


class RegistrationView(StudentChoice):
    registered_at: str
    withdrawn_at: str | None

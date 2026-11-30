from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

RecordId = Annotated[str, Field(min_length=36, max_length=36)]


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class CourseSelection(Input):
    course_id: RecordId
    required: bool = True
    prerequisite_course_ids: list[RecordId] = Field(default_factory=list, max_length=199)


class ElectiveBasketInput(Input):
    name: str = Field(min_length=1, max_length=100)
    minimum_passes: int = Field(ge=1, le=200)
    maximum_per_section: int = Field(ge=1, le=200)
    course_ids: list[RecordId] = Field(min_length=2, max_length=200)


class EquivalencyInput(Input):
    source_course_id: RecordId
    target_course_id: RecordId


class CurriculumInput(Input):
    regulation_id: RecordId
    title: str = Field(min_length=1, max_length=160)
    expected_version: int = Field(ge=0)
    courses: list[CourseSelection] = Field(min_length=1, max_length=200)
    elective_baskets: list[ElectiveBasketInput] = Field(default_factory=list, max_length=100)
    equivalencies: list[EquivalencyInput] = Field(default_factory=list, max_length=200)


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


class PrerequisiteView(BaseModel):
    course_id: str
    prerequisite_course_id: str
    prerequisite_code: str
    prerequisite_name: str


class ElectiveBasketSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    minimum_passes: int
    maximum_per_section: int


class ElectiveBasketView(ElectiveBasketSummary):
    course_ids: list[str] = Field(default_factory=list)


class EquivalencyView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_course_id: str
    target_course_id: str
    source_code: str
    source_name: str
    source_program: str


class CurriculumView(BaseModel):
    id: str
    regulation_id: str
    title: str
    version: int
    published_at: str
    courses: list[CourseView]
    prerequisites: list[PrerequisiteView] = Field(default_factory=list)
    elective_baskets: list[ElectiveBasketView] = Field(default_factory=list)
    equivalencies: list[EquivalencyView] = Field(default_factory=list)


class OfferingView(BaseModel):
    id: str
    section_id: str
    curriculum_id: str
    course: CourseView
    capacity: int
    registered_count: int
    registration_open: bool
    prerequisites: list[PrerequisiteView] = Field(default_factory=list)
    elective_basket: ElectiveBasketSummary | None = None
    equivalencies: list[EquivalencyView] = Field(default_factory=list)
    version: int


class StudentChoice(BaseModel):
    id: str
    name: str
    registration_number: str


class RegistrationView(StudentChoice):
    registered_at: str
    withdrawn_at: str | None

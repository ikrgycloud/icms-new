from datetime import date, time
from decimal import Decimal
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.core.schemas import Named, Page
from backend.app.directory.schemas import RoomKind
from backend.app.teaching.schemas import Input, RecordId, StudentChoice

SessionKind = Literal["lecture", "laboratory"]


class Period(Input):
    room_id: RecordId
    session_date: date
    starts_at: time
    ends_at: time
    session_kind: SessionKind | None = None

    @model_validator(mode="after")
    def validate_clock(self) -> Self:
        if self.starts_at.tzinfo or self.ends_at.tzinfo:
            raise ValueError("Use the campus local clock without a UTC offset")
        if any(clock.second or clock.microsecond for clock in (self.starts_at, self.ends_at)):
            raise ValueError("Enter start and end times in whole minutes")
        if self.starts_at >= self.ends_at:
            raise ValueError("The end time must be after the start time")
        return self


class SessionInput(Period):
    offering_id: RecordId


class Reschedule(Period):
    version: int = Field(ge=1)


class Cancel(Input):
    version: int = Field(ge=1)


class RoomChoice(Named):
    room_kind: RoomKind | None = None
    room_capacity: int | None = None


class SessionView(BaseModel):
    id: str
    offering_id: str
    course_code: str
    course_name: str
    room_id: str
    room_name: str
    room_kind: RoomKind
    room_capacity: int | None
    session_date: date
    starts_at: time
    ends_at: time
    version: int
    status: str
    session_kind: SessionKind
    faculty: list[Named] = Field(default_factory=list)


class Mark(StrEnum):
    PRESENT = "present"
    LATE = "late"
    ABSENT = "absent"
    EXCUSED = "excused"


class MarkInput(Input):
    student_id: RecordId
    mark: Mark


class AttendanceInput(Input):
    version: int = Field(ge=1)
    marks: list[MarkInput] = Field(min_length=1, max_length=5000)
    finalize: bool = False


class AttendanceEntry(StudentChoice):
    mark: Mark | None


class AttendanceSheet(BaseModel):
    version: int
    status: str
    students: list[AttendanceEntry]


class AttendanceSummary(StudentChoice):
    present: int
    late: int
    absent: int
    excused: int


class CorrectionInput(Input):
    student_id: RecordId
    expected_mark: Mark
    requested_mark: Mark
    reason: str = Field(min_length=1, max_length=600)


class CorrectionView(BaseModel):
    approval_id: str
    student_id: str
    student_name: str
    registration_number: str
    course_code: str
    session_date: date
    previous_mark: Mark
    requested_mark: Mark
    reason: str
    status: str
    submitted_at: str


class PolicyInput(Input):
    version: int = Field(ge=0)
    minimum_percent: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    late_as_present: bool
    excused_in_total: bool


class PolicyView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    minimum_percent: Decimal
    late_as_present: bool
    excused_in_total: bool


class EligibilityRow(AttendanceSummary):
    rate_percent: Decimal | None
    status: str


class EligibilityView(Page[EligibilityRow]):
    policy: PolicyView | None

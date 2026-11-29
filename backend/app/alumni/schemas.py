from datetime import date

from pydantic import BaseModel, EmailStr, Field

from backend.app.teaching.schemas import Input


class AlumniSummary(BaseModel):
    student_id: str
    name: str
    registration_number: str
    institution_name: str
    credential: str
    award_date: date
    employer: str | None
    position: str | None
    archived: bool


class AlumniView(AlumniSummary):
    contact_email: str | None
    employment_city: str | None
    converted_at: str
    version: int


class AlumniEdit(Input):
    version: int = Field(ge=1)
    contact_email: EmailStr | None = Field(default=None, max_length=200)
    employer: str | None = Field(default=None, min_length=1, max_length=160)
    position: str | None = Field(default=None, min_length=1, max_length=120)
    employment_city: str | None = Field(default=None, min_length=1, max_length=120)
    archived: bool = False

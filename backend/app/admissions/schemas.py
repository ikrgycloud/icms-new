from pydantic import BaseModel


class ApplicationView(BaseModel):
    id: str
    institution_id: str
    institution_name: str
    applicant_name: str
    email: str
    intake: str
    status: str
    version: int
    approval_id: str | None
    created_at: str


class StudentView(BaseModel):
    id: str
    institution_id: str
    institution_name: str
    application_id: str
    registration_number: str
    name: str
    intake: str
    enrolled_at: str
    initial_section_id: str | None
    initial_section_name: str | None
    current_section_id: str | None
    current_section_name: str | None
    academic_standing: str

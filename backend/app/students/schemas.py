from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, PastDate, model_validator

from backend.app.teaching.schemas import Input

ContactKind = Literal["guardian", "emergency"]


def check_phone(value: str) -> str:
    if not 7 <= sum(character.isdigit() for character in value) <= 15:
        raise ValueError("Enter a valid phone number")
    return value


Phone = Annotated[str, Field(max_length=32, pattern=r"^\+?[0-9(). -]+$"), AfterValidator(check_phone)]
Address = Annotated[str, Field(min_length=1, max_length=400)]
Email = Annotated[EmailStr, Field(max_length=200)]
Version = Annotated[int, Field(ge=0)]


class ProfileInput(Input):
    version: Version
    preferred_name: str | None = Field(default=None, min_length=1, max_length=160)
    birth_date: PastDate | None = None
    email: Email | None = None
    phone: Phone | None = None
    address: Address | None = None


class ContactInput(Input):
    version: Version
    kind: ContactKind
    name: str = Field(min_length=1, max_length=160)
    relationship: str = Field(min_length=1, max_length=80)
    phone: Phone | None = None
    email: Email | None = None
    address: Address | None = None
    is_primary: bool = False

    @model_validator(mode="after")
    def check_channel(self):
        if self.phone is None and (self.kind == "emergency" or self.email is None):
            raise ValueError(
                "Emergency contacts need a phone number. Guardians need a phone number or email."
            )
        return self


class ContactView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: ContactKind
    name: str
    relationship: str
    phone: str | None
    email: str | None
    address: str | None
    is_primary: bool


class ProfileView(BaseModel):
    student_id: str
    legal_name: str
    registration_number: str
    intake: str
    preferred_name: str | None = None
    birth_date: date | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    version: int = 0
    updated_at: str | None = None
    contacts: list[ContactView]

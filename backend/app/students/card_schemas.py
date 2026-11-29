import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from backend.app.core.schemas import Page
from backend.app.teaching.schemas import Input


class IssueCard(Input):
    valid_until: date


class RevokeCard(Input):
    reason: str = Field(min_length=1, max_length=300)


class VerifyCard(Input):
    number: str = Field(max_length=25)

    @field_validator("number")
    @classmethod
    def normalize_number(cls, value: str) -> str:
        number = value.upper().replace("-", "").replace(" ", "")
        if re.fullmatch(r"[A-F0-9]{16}", number) is None:
            raise ValueError("Enter the card's 16-character verification number")
        return number


class CardView(BaseModel):
    number: str
    student_name: str
    registration_number: str
    institution_name: str
    issued_on: date
    valid_until: date
    status: Literal["valid", "expired", "revoked", "on_hold"]


class IssuedCard(CardView):
    revoked_at: str | None
    revocation_reason: str | None


class StudentCards(Page[IssuedCard]):
    name: str
    registration_number: str
    current_card: IssuedCard | None
    eligible_to_issue: bool

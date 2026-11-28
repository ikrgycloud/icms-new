from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class NameInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=200)


class DirectoryCreate(NameInput):
    parent_id: str | None = Field(default=None, min_length=36, max_length=36)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    school_id: str | None = Field(default=None, min_length=36, max_length=36)


class DirectoryUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    active: bool | None = None
    city: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    school_id: str | None = Field(default=None, min_length=36, max_length=36)

    @model_validator(mode="after")
    def validate_change(self) -> Self:
        if not self.model_fields_set - {"version"}:
            raise ValueError("Provide at least one change")
        for field in ("name", "active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} may not be null")
        return self


class RegistryItem(BaseModel):
    id: str
    name: str
    active: bool
    version: int
    parent_id: str | None
    parent_name: str | None
    institution_id: str | None
    campus_id: str | None
    category: str | None
    city: str | None
    school_id: str | None


class RegistryPage(BaseModel):
    items: list[RegistryItem]
    total: int


Status = Literal["active", "suspended"]

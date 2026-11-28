from pydantic import BaseModel


class Page[T](BaseModel):
    items: list[T]
    has_more: bool


class Named(BaseModel):
    id: str
    name: str

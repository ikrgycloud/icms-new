from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class RegistryRecord:
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean(), default=True, server_default=true())
    version: Mapped[int] = mapped_column(default=1, server_default="1")


class Group(RegistryRecord, Base):
    __tablename__ = "education_groups"
    __table_args__ = (UniqueConstraint("name"),)


class Institution(RegistryRecord, Base):
    __tablename__ = "institutions"
    __table_args__ = (
        UniqueConstraint("group_id", "name"),
        UniqueConstraint("id", "group_id", name="uq_institutions_tenant"),
    )

    group_id: Mapped[str] = mapped_column(ForeignKey("education_groups.id"), index=True)
    category: Mapped[str | None] = mapped_column(String(60))
    city: Mapped[str | None] = mapped_column(String(120))


class Campus(RegistryRecord, Base):
    __tablename__ = "campuses"
    __table_args__ = (UniqueConstraint("institution_id", "name"),)

    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), index=True)
    city: Mapped[str | None] = mapped_column(String(120))


class School(RegistryRecord, Base):
    __tablename__ = "schools"
    __table_args__ = (UniqueConstraint("campus_id", "name"), UniqueConstraint("id", "campus_id"))

    campus_id: Mapped[str] = mapped_column(ForeignKey("campuses.id"), index=True)


class Department(RegistryRecord, Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("campus_id", "name"),
        ForeignKeyConstraint(
            ["school_id", "campus_id"], ["schools.id", "schools.campus_id"], name="fk_department_school"
        ),
    )

    campus_id: Mapped[str] = mapped_column(ForeignKey("campuses.id"), index=True)
    school_id: Mapped[str | None] = mapped_column(String(36))


class Program(RegistryRecord, Base):
    __tablename__ = "programs"
    __table_args__ = (UniqueConstraint("department_id", "name"),)

    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"), index=True)


class Room(RegistryRecord, Base):
    __tablename__ = "campus_rooms"
    __table_args__ = (UniqueConstraint("campus_id", "name"),)

    campus_id: Mapped[str] = mapped_column(ForeignKey("campuses.id"), index=True)
    room_kind: Mapped[str] = mapped_column(
        String(12), CheckConstraint("room_kind IN ('classroom', 'laboratory')"), server_default="classroom"
    )
    room_capacity: Mapped[int | None] = mapped_column(
        CheckConstraint(
            "(room_capacity IS NOT NULL AND room_capacity BETWEEN 1 AND 5000) OR (room_capacity IS NULL AND room_kind = 'classroom')"
        )
    )

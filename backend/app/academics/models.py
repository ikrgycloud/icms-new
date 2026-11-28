from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.directory.models import RegistryRecord


class Regulation(RegistryRecord, Base):
    __tablename__ = "academic_regulations"
    __table_args__ = (UniqueConstraint("program_id", "name"),)

    program_id: Mapped[str] = mapped_column(ForeignKey("programs.id"), index=True)


class CalendarWindow:
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)


class AcademicYear(RegistryRecord, CalendarWindow, Base):
    __tablename__ = "academic_years"
    __table_args__ = (UniqueConstraint("regulation_id", "name"), CheckConstraint("starts_on <= ends_on"))

    regulation_id: Mapped[str] = mapped_column(ForeignKey("academic_regulations.id"), index=True)


class Semester(RegistryRecord, CalendarWindow, Base):
    __tablename__ = "academic_semesters"
    __table_args__ = (UniqueConstraint("academic_year_id", "name"), CheckConstraint("starts_on <= ends_on"))

    academic_year_id: Mapped[str] = mapped_column(ForeignKey("academic_years.id"), index=True)


class Section(RegistryRecord, Base):
    __tablename__ = "academic_sections"
    __table_args__ = (UniqueConstraint("semester_id", "name"),)

    semester_id: Mapped[str] = mapped_column(ForeignKey("academic_semesters.id"), index=True)


class Course(RegistryRecord, Base):
    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("program_id", "name"),
        UniqueConstraint("program_id", "code"),
        CheckConstraint("credits >= 0"),
    )

    program_id: Mapped[str] = mapped_column(ForeignKey("programs.id"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    credits: Mapped[Decimal] = mapped_column(Numeric(6, 2))

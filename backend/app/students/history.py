import csv
import io
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field, field_serializer
from sqlalchemy import and_, case, func, select, true

from backend.app.academics.models import AcademicYear, Section, Semester
from backend.app.admissions.models import Student
from backend.app.admissions.service import scoped_student
from backend.app.assessments.course_models import CourseResult, CourseResultBatch
from backend.app.core.database import Database, commit, iso_utc
from backend.app.core.schemas import Named, Page
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.progression.placement import effective_section_id
from backend.app.progression.schemas import PlacementHistory
from backend.app.progression.service import placement_history
from backend.app.teaching.models import CurriculumCourse, Offering, Registration
from backend.app.teaching.schemas import Input, RecordId

router = APIRouter(
    prefix="/groups/{group_id}/students/{student_id}/academic-history", tags=["Academic history"]
)
Outcome = Literal["awaiting_result", "withdrawn", "passed", "failed", "incomplete"]
Offset = Annotated[int, Query(ge=0, le=100_000)]


class HistoryFilters(Input):
    q: str = Field(default="", max_length=160)
    year_id: RecordId | None = None
    outcome: Outcome | None = None


class HistoryPageFilters(HistoryFilters):
    offset: int = Field(default=0, ge=0, le=100_000)


class CourseAttempt(BaseModel):
    offering_id: str
    code: str
    course_name: str
    academic_year: str
    semester: str
    section: str
    registered_at: datetime
    withdrawn_at: datetime | None
    outcome: Outcome
    percentage: Decimal | None
    earned_credits: Decimal | None
    published_at: datetime | None

    @field_serializer("registered_at", "withdrawn_at", "published_at")
    def timestamp(self, value: datetime | None) -> str | None:
        return iso_utc(value) if value else None


class AcademicHistory(Page[CourseAttempt]):
    name: str
    registration_number: str
    enrolled_at: str
    first_placement: str | None
    current_placement: str | None
    total_attempts: int
    earned_credits: Decimal


Filters = Annotated[HistoryFilters, Query()]
PageFilters = Annotated[HistoryPageFilters, Query()]


def course_attempts(student):
    outcome = case(
        (CourseResult.outcome.is_not(None), CourseResult.outcome),
        (Registration.withdrawn_at.is_not(None), "withdrawn"),
        else_="awaiting_result",
    )
    return (
        select(
            Offering.id.label("offering_id"),
            Offering.course_id,
            CurriculumCourse.code,
            CurriculumCourse.name.label("course_name"),
            AcademicYear.id.label("year_id"),
            AcademicYear.name.label("academic_year"),
            AcademicYear.regulation_id,
            Semester.name.label("semester"),
            Semester.starts_on.label("term_start"),
            Semester.ends_on.label("term_end"),
            Section.name.label("section"),
            Registration.registered_at,
            Registration.withdrawn_at,
            outcome.label("outcome"),
            CourseResult.percentage,
            CourseResult.credits.label("earned_credits"),
            CourseResult.batch_id.label("result_batch_id"),
            case((CourseResult.outcome.is_not(None), CourseResultBatch.published_at)).label("published_at"),
        )
        .select_from(Registration)
        .join(Offering, Offering.id == Registration.offering_id)
        .join(
            CurriculumCourse,
            and_(
                CurriculumCourse.curriculum_id == Offering.curriculum_id,
                CurriculumCourse.course_id == Offering.course_id,
            ),
        )
        .join(Section, Section.id == Offering.section_id)
        .join(Semester, Semester.id == Section.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .outerjoin(
            CourseResultBatch,
            and_(
                CourseResultBatch.offering_id == Offering.id,
                CourseResultBatch.group_id == student.group_id,
                CourseResultBatch.institution_id == student.institution_id,
                CourseResultBatch.published_at.is_not(None),
            ),
        )
        .outerjoin(
            CourseResult,
            and_(
                CourseResult.batch_id == CourseResultBatch.id,
                CourseResult.offering_id == Offering.id,
                CourseResult.student_id == Registration.student_id,
            ),
        )
        .where(Registration.student_id == student.id)
    )


def matching_attempts(student, filters):
    rows = course_attempts(student).subquery()
    query = select(rows)
    if filters.q:
        query = query.where(
            rows.c.code.icontains(filters.q, autoescape=True)
            | rows.c.course_name.icontains(filters.q, autoescape=True)
        )
    if filters.year_id:
        query = query.where(rows.c.year_id == filters.year_id)
    if filters.outcome:
        query = query.where(rows.c.outcome == filters.outcome)
    return query.cte("matching_attempts")


def dated_rows(records):
    return select(records).order_by(records.c.term_start.desc(), records.c.code, records.c.offering_id)


def history_totals(records):
    earned_by_course = (
        select(func.max(records.c.earned_credits).label("credits"))
        .where(records.c.outcome == "passed")
        .group_by(records.c.course_id)
        .subquery()
    )
    credits = select(func.coalesce(func.sum(earned_by_course.c.credits), 0)).scalar_subquery()
    return select(func.count().label("total"), credits.label("earned")).select_from(records).subquery()


def placements_for(session, student):
    current = session.scalar(
        select(effective_section_id()).select_from(Student).where(Student.id == student.id)
    )
    paths = session.execute(
        select(Section.id, Section.name, Semester.name, AcademicYear.name)
        .select_from(Section)
        .join(Semester, Semester.id == Section.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .where(
            Section.id.in_([section_id for section_id in (student.initial_section_id, current) if section_id])
        )
    ).all()
    labels = {section_id: f"{section} · {term} · {year}" for section_id, section, term, year in paths}
    return labels.get(student.initial_section_id), labels.get(current)


@router.get("", response_model=AcademicHistory)
def academic_history(
    group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, filters: PageFilters
):
    student, application = scoped_student(
        session, actor, group_id, student_id, Permission.STUDENT_HISTORY_READ
    )
    records = matching_attempts(student, filters)
    page = dated_rows(records).offset(filters.offset).limit(26).subquery()
    totals = history_totals(records)
    rows = (
        session.execute(
            select(totals, page)
            .select_from(totals)
            .outerjoin(page, true())
            .order_by(page.c.term_start.desc(), page.c.code, page.c.offering_id)
        )
        .mappings()
        .all()
    )
    initial, current = placements_for(session, student)
    return AcademicHistory(
        name=application.applicant_name,
        registration_number=student.registration_number,
        enrolled_at=iso_utc(student.enrolled_at),
        first_placement=initial,
        current_placement=current,
        total_attempts=rows[0]["total"],
        earned_credits=rows[0]["earned"],
        items=[CourseAttempt.model_validate(row) for row in rows[:25] if row["offering_id"]],
        has_more=len(rows) > 25,
    )


@router.get("/years", response_model=list[Named])
def academic_years(group_id: str, student_id: RecordId, actor: CurrentActor, session: Database):
    student, _ = scoped_student(session, actor, group_id, student_id, Permission.STUDENT_HISTORY_READ)
    attempts = course_attempts(student).subquery()
    rows = session.execute(
        select(attempts.c.year_id, attempts.c.academic_year)
        .distinct()
        .order_by(attempts.c.academic_year.desc())
    )
    return [Named(id=year_id, name=name) for year_id, name in rows]


@router.get("/placements", response_model=Page[PlacementHistory])
def placements(
    group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    permission = Permission.STUDENT_HISTORY_READ
    student, _ = scoped_student(session, actor, group_id, student_id, permission)
    return placement_history(session, actor, student, permission, offset)


def csv_text(value):
    # Spreadsheet programs interpret leading operators as formula syntax in text cells.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.post("/export", response_class=Response)
def export_history(
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
    filters: Filters,
):
    student, _ = scoped_student(session, actor, group_id, student_id, Permission.STUDENT_HISTORY_READ)
    institution_scope(session, actor, group_id, Permission.STUDENT_HISTORY_EXPORT, student.institution_id)
    rows = session.execute(dated_rows(matching_attempts(student, filters))).mappings().all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        (
            "Registration number",
            "Academic year",
            "Semester",
            "Section",
            "Course code",
            "Course",
            "Outcome",
            "Result percentage",
            "Earned credits",
            "Published",
            "Registered",
            "Withdrawn",
        )
    )
    for row in rows:
        writer.writerow(
            map(
                csv_text,
                (
                    student.registration_number,
                    row["academic_year"],
                    row["semester"],
                    row["section"],
                    row["code"],
                    row["course_name"],
                    row["outcome"],
                    row["percentage"],
                    row["earned_credits"],
                    iso_utc(row["published_at"]) if row["published_at"] else None,
                    iso_utc(row["registered_at"]),
                    iso_utc(row["withdrawn_at"]) if row["withdrawn_at"] else None,
                ),
            )
        )
    actor.record(
        session,
        request,
        group_id,
        "student.history_exported",
        student.id,
        institution_id=student.institution_id,
        data={"attempts": len(rows)},
    )
    commit(session)
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="academic-history.csv"'},
    )

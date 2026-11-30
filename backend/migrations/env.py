from alembic import context
from sqlalchemy import create_engine, pool, text

# Import the models into the shared metadata without starting the application.
from backend.app.academics import models as academic_models
from backend.app.academics.calendar_models import CalendarEntry, CalendarRevision
from backend.app.academics.capacity import SectionCapacity
from backend.app.admissions import models as admissions_models
from backend.app.alumni import models as alumni_models
from backend.app.assessments import course_models as course_result_models
from backend.app.assessments import models as assessment_models
from backend.app.audit import models as audit_models
from backend.app.core.config import load_database_url
from backend.app.core.database import Base
from backend.app.directory import models as directory_models
from backend.app.faculty.models import FacultyAllocation, FacultyMember
from backend.app.faculty.planning_models import FacultyPlanningPolicy
from backend.app.governance import models as governance_models
from backend.app.graduation import models as graduation_models
from backend.app.identity import models as identity_models
from backend.app.placements import models as placement_models
from backend.app.progression import models as progression_models
from backend.app.standing import models as standing_models
from backend.app.students import models as student_models
from backend.app.students.cards import StudentIdCard
from backend.app.teaching import models as teaching_models
from backend.app.teaching.electives import ElectiveBasket, ElectiveBasketCourse
from backend.app.teaching.equivalencies import CurriculumEquivalency
from backend.app.teaching.prerequisites import CurriculumPrerequisite
from backend.app.timetable import models as timetable_models

assert (
    academic_models.Section.metadata
    is teaching_models.Offering.metadata
    is timetable_models.Attendance.metadata
    is Base.metadata
)
assert admissions_models.Application.metadata is governance_models.Approval.metadata is Base.metadata
assert assessment_models.Assessment.metadata is Base.metadata
assert course_result_models.CourseResult.metadata is Base.metadata
assert progression_models.Rollover.metadata is Base.metadata
assert standing_models.StandingChange.metadata is Base.metadata
assert student_models.StudentProfile.metadata is Base.metadata
assert graduation_models.Graduation.metadata is Base.metadata
assert alumni_models.AlumniRecord.metadata is Base.metadata
assert SectionCapacity.metadata is Base.metadata
assert CalendarRevision.metadata is CalendarEntry.metadata is Base.metadata
assert FacultyMember.metadata is FacultyAllocation.metadata is Base.metadata
assert FacultyPlanningPolicy.metadata is Base.metadata
assert StudentIdCard.metadata is Base.metadata
assert placement_models.SectionChange.metadata is Base.metadata
assert CurriculumPrerequisite.metadata is Base.metadata
assert ElectiveBasket.metadata is ElectiveBasketCourse.metadata is Base.metadata
assert CurriculumEquivalency.metadata is Base.metadata
assert audit_models.AuditEntry.metadata is directory_models.Group.metadata is identity_models.User.metadata
url = load_database_url()


def run_migrations(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online():
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    try:
        if engine.dialect.name == "postgresql":
            with engine.begin() as connection:
                acquired = connection.scalar(
                    text("SELECT pg_try_advisory_xact_lock(hashtext('icms-schema-migrations'))")
                )
                if not acquired:
                    raise RuntimeError("Another ICMS migration is in progress")
                run_migrations(connection)
        else:
            with engine.connect() as connection:
                run_migrations(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    run_online()

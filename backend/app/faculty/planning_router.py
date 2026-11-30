from datetime import date

from fastapi import APIRouter, HTTPException, Request

from backend.app.core.database import Database, commit, uid, utcnow
from backend.app.directory.catalog import require_active
from backend.app.faculty.planning import (
    PlanningInput,
    PublishedPlanningRules,
    WeeklyWorkload,
    earliest_week_day,
    last_week_day,
    minutes,
    plan_view,
    planning_history,
    validate_existing_timetable,
    workload_sessions,
)
from backend.app.faculty.planning_models import FacultyPlanningPolicy
from backend.app.faculty.service import faculty_context
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor
from backend.app.teaching.schemas import RecordId
from backend.app.teaching.scope import lock_institution

router = APIRouter(prefix="/groups/{group_id}/faculty", tags=["Faculty availability and workload"])


@router.get("/{faculty_id}/planning", response_model=PublishedPlanningRules | None)
def planning(group_id: str, faculty_id: RecordId, actor: CurrentActor, session: Database):
    faculty_context(session, actor, group_id, faculty_id, Permission.ACADEMIC_READ)
    current = session.scalar(planning_history(faculty_id).limit(1))
    return plan_view(current) if current else None


@router.post("/{faculty_id}/planning", response_model=PublishedPlanningRules, status_code=201)
def publish_planning(
    body: PlanningInput,
    group_id: str,
    faculty_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    faculty, path = faculty_context(session, actor, group_id, faculty_id, Permission.ACADEMIC_PLAN)
    institution = lock_institution(session, path)
    session.refresh(faculty)
    require_active(path)
    if not faculty.active:
        raise HTTPException(409, "Activate this faculty member before publishing a teaching policy")
    current = session.scalar(planning_history(faculty_id).limit(1))
    version = current.version if current else 0
    if body.expected_version != version:
        raise HTTPException(409, "Reload the current faculty teaching policy")
    effective_on = utcnow().date()
    validate_existing_timetable(session, faculty, body, effective_on)
    row = FacultyPlanningPolicy(
        id=uid(),
        faculty_id=faculty.id,
        version=version + 1,
        effective_on=effective_on,
        published_at=utcnow(),
        published_by=actor.user.id,
        **body.model_dump(mode="json", exclude={"expected_version"}),
    )
    session.add(row)
    actor.record(
        session,
        request,
        group_id,
        "faculty.planning_published",
        row.id,
        institution_id=institution.id,
        data={
            "faculty_id": faculty.id,
            "version": row.version,
            "effective_on": effective_on.isoformat(),
            "weekly_minutes_limit": row.weekly_minutes_limit,
            "windows": len(row.weekly_windows),
            "unavailable_ranges": len(row.unavailable_dates),
        },
    )
    result = plan_view(row)
    commit(session)
    return result


@router.get("/{faculty_id}/workload", response_model=WeeklyWorkload)
def workload(
    group_id: str, faculty_id: RecordId, actor: CurrentActor, session: Database, week_of: date | None = None
):
    faculty_context(session, actor, group_id, faculty_id, Permission.ACADEMIC_READ)
    start = earliest_week_day(week_of or utcnow().date())
    end = last_week_day(start)
    periods = session.scalars(workload_sessions(faculty_id, start, through=end)).all()
    policy = session.scalar(
        planning_history(faculty_id).where(FacultyPlanningPolicy.effective_on <= end).limit(1)
    )
    return WeeklyWorkload(
        starts_on=start,
        ends_on=end,
        session_count=len(periods),
        scheduled_minutes=sum(map(minutes, periods)),
        finalized_minutes=sum(minutes(item) for item in periods if item.finalized_at is not None),
        weekly_minutes_limit=policy.weekly_minutes_limit if policy else None,
    )

from collections import defaultdict
from datetime import date, time, timedelta
from typing import Self

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from backend.app.core.database import iso_utc
from backend.app.faculty.models import FacultyAllocation, FacultyMember
from backend.app.faculty.planning_models import FacultyPlanningPolicy
from backend.app.faculty.service import current_allocations
from backend.app.teaching.schemas import Input
from backend.app.timetable.models import TeachingSession


class WeeklyWindow(Input):
    weekday: int = Field(ge=0, le=6)
    starts_at: time
    ends_at: time

    @model_validator(mode="after")
    def validate_clock(self) -> Self:
        if any(clock.tzinfo or clock.second or clock.microsecond for clock in (self.starts_at, self.ends_at)):
            raise ValueError("Use local time in whole minutes")
        if self.starts_at >= self.ends_at:
            raise ValueError("Availability ends after it starts")
        return self


class UnavailableDates(Input):
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.starts_on > self.ends_on:
            raise ValueError("The last unavailable day must be on or after the first")
        return self


class PlanningRules(Input):
    model_config = ConfigDict(from_attributes=True)

    weekly_minutes_limit: int | None = Field(default=None, ge=1, le=10_080)
    weekly_windows: list[WeeklyWindow] = Field(default_factory=list, max_length=70)
    unavailable_dates: list[UnavailableDates] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_intervals(self) -> Self:
        windows = sorted(self.weekly_windows, key=lambda item: (item.weekday, item.starts_at))
        merged = []
        for item in windows:
            previous = merged[-1] if merged else None
            if previous and previous.weekday == item.weekday:
                if previous.ends_at > item.starts_at:
                    raise ValueError("Weekly availability windows on the same day must be separate")
                if previous.ends_at == item.starts_at:
                    merged[-1] = previous.model_copy(update={"ends_at": item.ends_at})
                    continue
            merged.append(item)
        self.weekly_windows = merged
        exceptions = sorted(self.unavailable_dates, key=lambda item: item.starts_on)
        if any(a.ends_on >= b.starts_on for a, b in zip(exceptions, exceptions[1:])):
            raise ValueError("Unavailable date ranges must be separate")
        return self


class PlanningInput(PlanningRules):
    expected_version: int = Field(ge=0, lt=2_147_483_647)


class PublishedPlanningRules(PlanningRules):
    version: int
    effective_on: date
    published_at: str


class WeeklyWorkload(BaseModel):
    starts_on: date
    ends_on: date
    session_count: int
    scheduled_minutes: int
    finalized_minutes: int
    weekly_minutes_limit: int | None


def plan_view(row):
    return PublishedPlanningRules(
        version=row.version,
        effective_on=row.effective_on,
        published_at=iso_utc(row.published_at),
        weekly_minutes_limit=row.weekly_minutes_limit,
        weekly_windows=row.weekly_windows,
        unavailable_dates=row.unavailable_dates,
    )


def planning_history(faculty_id):
    return (
        select(FacultyPlanningPolicy)
        .where(FacultyPlanningPolicy.faculty_id == faculty_id)
        .order_by(
            FacultyPlanningPolicy.version.desc(),
        )
    )


def earliest_week_day(day):
    return day - timedelta(days=day.weekday())


def last_week_day(monday):
    return date.fromordinal(min(monday.toordinal() + 6, date.max.toordinal()))


def minutes(period):
    return 60 * (period.ends_at.hour - period.starts_at.hour) + (
        period.ends_at.minute - period.starts_at.minute
    )


def workload_sessions(faculty_id, starting_on, *, through=None, except_id=None):
    query = (
        select(TeachingSession)
        .join(FacultyAllocation, FacultyAllocation.offering_id == TeachingSession.offering_id)
        .where(
            FacultyAllocation.faculty_id == faculty_id,
            current_allocations(FacultyAllocation, TeachingSession.session_date),
            TeachingSession.cancelled_at.is_(None),
            TeachingSession.session_date >= starting_on,
        )
    )
    if through is not None:
        query = query.where(TeachingSession.session_date <= through)
    if except_id:
        query = query.where(TeachingSession.id != except_id)
    return query.order_by(TeachingSession.session_date, TeachingSession.starts_at, TeachingSession.id)


def unavailable(policy, period):
    if any(item.starts_on <= period.session_date <= item.ends_on for item in policy.unavailable_dates):
        return True
    return bool(policy.weekly_windows) and not any(
        item.weekday == period.session_date.weekday()
        and item.starts_at <= period.starts_at
        and period.ends_at <= item.ends_at
        for item in policy.weekly_windows
    )


def weekly_totals(periods):
    totals = defaultdict(int)
    for period in periods:
        totals[earliest_week_day(period.session_date)] += minutes(period)
    return totals


def check_limits(faculty_name, policy, period, week_minutes, limit):
    if policy is not None and unavailable(policy, period):
        raise HTTPException(
            409,
            f"{faculty_name} is unavailable for teaching on {period.session_date.isoformat()} at those times",
        )
    if limit is not None and week_minutes > limit:
        week = earliest_week_day(period.session_date).isoformat()
        raise HTTPException(409, f"This would exceed {faculty_name}'s teaching limit for the week of {week}")


def validate_existing_timetable(session, faculty, new_policy, effective_on):
    rows = session.scalars(workload_sessions(faculty.id, earliest_week_day(effective_on))).all()
    totals = weekly_totals(rows)
    for period in rows:
        if period.session_date >= effective_on:
            check_limits(
                faculty.name,
                new_policy,
                period,
                totals[earliest_week_day(period.session_date)],
                new_policy.weekly_minutes_limit,
            )


def limits_for_new_sessions(session, faculty, periods, *, except_id=None):
    if not periods:
        return
    first_week = earliest_week_day(min(period.session_date for period in periods))
    latest = last_week_day(earliest_week_day(max(period.session_date for period in periods)))
    history = session.scalars(
        planning_history(faculty.id).where(FacultyPlanningPolicy.effective_on <= latest)
    ).all()
    if not history:
        return
    existing = session.scalars(
        workload_sessions(faculty.id, first_week, through=latest, except_id=except_id)
    ).all()
    totals = weekly_totals([*existing, *periods])
    policies = {}

    def by_date(day):
        if day not in policies:
            row = next((item for item in history if item.effective_on <= day), None)
            policies[day] = PlanningRules.model_validate(row) if row else None
        return policies[day]

    for period in periods:
        monday = earliest_week_day(period.session_date)
        weekly = by_date(last_week_day(monday))
        check_limits(
            faculty.name,
            by_date(period.session_date),
            period,
            totals[monday],
            weekly.weekly_minutes_limit if weekly else None,
        )


def check_session_planning(session, offering_id, period, except_id):
    faculty = session.scalars(
        select(FacultyMember)
        .join(FacultyAllocation)
        .where(
            FacultyAllocation.offering_id == offering_id,
            current_allocations(FacultyAllocation, period.session_date),
        )
    ).all()
    for instructor in faculty:
        limits_for_new_sessions(session, instructor, [period], except_id=except_id)

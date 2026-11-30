from concurrent.futures import ThreadPoolExecutor
from datetime import date, time

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.academics.calendar_models import CalendarEntry, CalendarRevision
from backend.app.core.database import set_tenant, uid
from backend.app.timetable.models import TeachingSession
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, setup_assessment_offering


def calendar_entry(kind, title, starts_on, ends_on=None):
    return {"kind": kind, "title": title, "starts_on": starts_on, "ends_on": ends_on or starts_on}


def test_published_calendars_are_scoped_and_protect_holiday_scheduling(icms):
    root, group, institution, section, offering = setup_assessment_offering(icms)
    _, other_group = icms.group("Other calendar group", "foreign-calendar-owner")
    calendar_url = f"{root}/academic-calendars"
    sessions = f"{root}/timetable/sessions"
    with icms.client(OWNER) as owner:
        [year] = checked(owner.get(f"{calendar_url}/years"))
        url = f"{calendar_url}/years/{year['id']}"
        assert checked(owner.get(url))["publication"] is None
        room = checked(
            owner.post(
                f"{root}/directory/room",
                json={
                    "parent_id": section["campus_id"],
                    "name": "Calendar test room",
                },
            ),
            201,
        )["id"]
        slot = {"offering_id": offering, "room_id": room, "starts_at": "09:00", "ends_at": "10:00"}
        schedule = checked(owner.post(sessions, json=slot | {"session_date": "2026-11-10"}), 201)
        date_conflict = calendar_entry("holiday", "Conflicting closure", "2026-11-10")
        checked(owner.post(url, json={"expected_version": 0, "entries": [date_conflict]}), 409)
        event = calendar_entry("event", "Student debate", "2026-11-10")
        holiday = calendar_entry("holiday", "Founders' Day", "2026-11-12", "2026-11-13")
        later = calendar_entry("milestone", "Year-end review", "2027-06-28")
        for invalid in (
            [event, event],
            [calendar_entry("event", "Outside year", "2028-02-01")],
            [calendar_entry("event", "Invalid window", "2026-11-14", "2026-11-09")],
        ):
            checked(owner.post(url, json={"expected_version": 0, "entries": invalid}), 422)
        first = checked(
            owner.post(url, json={"expected_version": 0, "entries": [event, holiday, later]}), 201
        )
        assert first["latest_version"] == 1
        assert [entry["title"] for entry in first["publication"]["entries"]] == [
            event["title"],
            holiday["title"],
            later["title"],
        ]
        section_data = checked(owner.get(f"{calendar_url}/sections/{section['id']}"))["publication"]
        assert [entry["title"] for entry in section_data["entries"]] == [event["title"], holiday["title"]]
        for blocked in ("2026-11-12", "2026-11-13"):
            response = owner.post(sessions, json=slot | {"session_date": blocked})
            checked(response, 409)
            assert "Founders" in response.text
        checked(
            owner.patch(
                f"{sessions}/{schedule['id']}",
                json={
                    "version": 1,
                    "room_id": room,
                    "session_date": "2026-11-12",
                    "starts_at": "09:00",
                    "ends_at": "10:00",
                },
            ),
            409,
        )
        checked(
            owner.patch(
                f"{root}/directory/academic-year/{year['id']}",
                json={
                    "version": 1,
                    "ends_on": "2027-06-15",
                },
            ),
            409,
        )

        outside = checked(
            owner.post(f"{root}/directory/institution", json={"name": "Unrelated calendar college"}), 201
        )
        icms.member(owner, root, "calendar-reader", ["academic.read"], "institution", institution)
        icms.member(
            owner,
            root,
            "calendar-elsewhere",
            ["academic.read", "academic.plan"],
            "institution",
            outside["id"],
        )
        with icms.client("calendar-reader") as reader, icms.client("calendar-elsewhere") as elsewhere:
            assert checked(reader.get(url))["publication"] == first["publication"]
            checked(reader.post(url, json={"expected_version": 1, "entries": []}), 403)
            checked(elsewhere.get(url), 404)
            checked(elsewhere.get(f"{calendar_url}/sections/{section['id']}"), 404)
            assert checked(elsewhere.get(f"{calendar_url}/years")) == []

        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.add(
                    TeachingSession(
                        id=uid(),
                        offering_id=offering,
                        room_id=room,
                        session_date=date(2026, 11, 12),
                        starts_at=time(9),
                        ends_at=time(10),
                    )
                )
                session.flush()
            session.rollback()
            set_tenant(session, group)
            revision = session.scalar(
                select(CalendarRevision.id).where(CalendarRevision.year_id == year["id"])
            )
            with pytest.raises(IntegrityError):
                session.execute(
                    update(CalendarEntry).where(CalendarEntry.revision_id == revision).values(title="Altered")
                )
            session.rollback()
            if session.get_bind().dialect.name == "postgresql":
                set_tenant(session, other_group)
                assert session.get(CalendarRevision, revision) is None
                assert session.get(CalendarEntry, (revision, 1)) is None

        race_day = "2026-11-16"
        race_holiday = calendar_entry("holiday", "Training closure", race_day)
        with ThreadPoolExecutor(max_workers=2) as pool:
            publish = pool.submit(owner.post, url, json={"expected_version": 1, "entries": [race_holiday]})
            timetable = pool.submit(owner.post, sessions, json=slot | {"session_date": race_day})
            outcomes = (publish.result().status_code, timetable.result().status_code)
        assert sorted(outcomes) == [201, 409]
        current = checked(owner.get(url))["latest_version"]
        checked(owner.post(url, json={"expected_version": 0, "entries": []}), 409)
        replacement = checked(owner.post(url, json={"expected_version": current, "entries": [event]}), 201)
        assert replacement["latest_version"] == current + 1
        assert checked(owner.get(url, params={"version": 1}))["publication"] == first["publication"]
        checked(owner.get(url, params={"version": current + 2}), 404)
        checked(owner.post(sessions, json=slot | {"session_date": "2026-11-12"}), 201)
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

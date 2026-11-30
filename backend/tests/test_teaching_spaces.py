from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, uid, utcnow
from backend.app.directory.models import Room
from backend.app.timetable.models import TeachingSession
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, setup_assessment_offering
from backend.tests.test_progression import create_section


def test_laboratory_type_and_seating_are_preserved_during_concurrent_writes(icms):
    root, group, institution, original, _ = setup_assessment_offering(icms)
    _, foreign_group = icms.group("Other teaching spaces", "outside-space-owner")
    day = utcnow().date() + timedelta(days=7)
    last_day = day + timedelta(days=30)
    with icms.client(OWNER) as owner:
        [year] = checked(owner.get(f"{root}/directory/academic-year"))["items"]
        if (
            not date.fromisoformat(year["starts_on"])
            <= day
            <= last_day
            <= date.fromisoformat(year["ends_on"])
        ):
            year = checked(
                owner.patch(
                    f"{root}/directory/academic-year/{year['id']}",
                    json={
                        "version": year["version"],
                        "starts_on": min(day.isoformat(), year["starts_on"]),
                        "ends_on": max(last_day.isoformat(), year["ends_on"]),
                    },
                )
            )
        section = create_section(
            owner, root, year["id"], "Lab planning semester", day.isoformat(), last_day.isoformat()
        )
        [curriculum] = checked(owner.get(f"{root}/teaching/sections/{section['id']}/curricula"))["items"]
        offering = checked(
            owner.post(
                f"{root}/teaching/offerings",
                json={
                    "section_id": section["id"],
                    "curriculum_id": curriculum["id"],
                    "course_id": curriculum["courses"][0]["course_id"],
                    "capacity": 3,
                },
            ),
            201,
        )
        rooms = f"{root}/directory/room"
        room_plan = {"parent_id": original["campus_id"], "room_kind": "laboratory"}
        checked(owner.post(rooms, json=room_plan | {"name": "Capacity required"}), 422)
        classroom = checked(
            owner.post(rooms, json={"parent_id": original["campus_id"], "name": "Lecture hall"}), 201
        )
        assert classroom["room_kind"] == "classroom" and classroom["room_capacity"] is None
        small = checked(
            owner.post(rooms, json=room_plan | {"name": "Two-seat laboratory", "room_capacity": 2}), 201
        )
        lab = checked(
            owner.post(rooms, json=room_plan | {"name": "Practical laboratory", "room_capacity": 3}), 201
        )
        race_lab = checked(
            owner.post(rooms, json=room_plan | {"name": "Shared laboratory", "room_capacity": 3}), 201
        )
        spaces = checked(
            owner.get(f"{root}/timetable/sections/{section['id']}/rooms?session_kind=laboratory")
        )
        assert {item["id"] for item in spaces} == {small["id"], lab["id"], race_lab["id"]}
        sessions = f"{root}/timetable/sessions"
        period = {
            "offering_id": offering["id"],
            "session_date": day.isoformat(),
            "starts_at": "09:00",
            "ends_at": "10:00",
        }
        practical = period | {"session_kind": "laboratory"}
        checked(owner.post(sessions, json=practical | {"room_id": classroom["id"]}), 422)
        checked(owner.post(sessions, json=practical | {"room_id": small["id"]}), 409)
        booked = checked(owner.post(sessions, json=practical | {"room_id": lab["id"]}), 201)
        assert booked["session_kind"] == "laboratory" and booked["room_kind"] == "laboratory"
        checked(owner.post(sessions, json=period | {"room_id": lab["id"]}), 409)
        checked(owner.patch(f"{rooms}/{lab['id']}", json={"version": 1, "room_kind": "classroom"}), 409)
        checked(owner.patch(f"{rooms}/{lab['id']}", json={"version": 1, "room_capacity": 2}), 409)
        capacity = {"version": 1, "capacity": 4, "registration_open": True}
        offer_url = f"{root}/teaching/offerings/{offering['id']}"
        checked(owner.patch(offer_url, json=capacity), 409)
        revised = checked(
            owner.patch(
                f"{sessions}/{booked['id']}",
                json={
                    "version": 1,
                    "room_id": lab["id"],
                    "session_date": day.isoformat(),
                    "starts_at": "09:15",
                    "ends_at": "10:15",
                },
            )
        )
        assert revised["session_kind"] == "laboratory"
        lecture = checked(
            owner.post(
                sessions, json=period | {"room_id": classroom["id"], "starts_at": "10:15", "ends_at": "11:15"}
            ),
            201,
        )
        assert lecture["session_kind"] == "lecture"
        lab_only = checked(
            owner.get(f"{root}/timetable/sections/{section['id']}/sessions?session_kind=laboratory")
        )
        assert [item["id"] for item in lab_only["items"]] == [booked["id"]]
        icms.member(owner, root, "space-read", ["academic.read"], "institution", institution)
        with icms.client("space-read") as reader:
            checked(reader.post(sessions, json=practical | {"room_id": lab["id"]}), 403)
            assert (
                checked(
                    reader.get(f"{root}/timetable/sections/{section['id']}/rooms?session_kind=laboratory")
                )
                == spaces
            )

        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.add(
                    TeachingSession(
                        id=uid(),
                        offering_id=offering["id"],
                        room_id=small["id"],
                        session_kind="laboratory",
                        session_date=day,
                        starts_at=time(14),
                        ends_at=time(15),
                    )
                )
                session.flush()
            session.rollback()
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.execute(update(Room).where(Room.id == lab["id"]).values(room_capacity=None))
            session.rollback()
            if session.get_bind().dialect.name == "postgresql":
                set_tenant(session, foreign_group)
                assert session.get(Room, lab["id"]) is None
                assert session.get(TeachingSession, booked["id"]) is None

        future = practical | {
            "room_id": race_lab["id"],
            "session_date": (day + timedelta(days=1)).isoformat(),
        }
        with ThreadPoolExecutor(max_workers=2) as pool:
            reservation = pool.submit(owner.post, sessions, json=future)
            modification = pool.submit(
                owner.patch, f"{rooms}/{race_lab['id']}", json={"version": 1, "room_capacity": 2}
            )
            results = reservation.result().status_code, modification.result().status_code
        assert results in {(201, 409), (409, 200)}
        checked(owner.post(f"{sessions}/{booked['id']}/cancel", json={"version": 2}))
        changed = checked(
            owner.patch(
                f"{rooms}/{lab['id']}", json={"version": 1, "room_kind": "classroom", "room_capacity": None}
            )
        )
        assert changed["room_kind"] == "classroom"
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

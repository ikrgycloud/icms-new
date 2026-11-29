from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant
from backend.app.timetable.models import Attendance, TeachingSession
from backend.tests.conftest import checked
from backend.tests.test_teaching import insert_placed_student, teaching_fixture


@pytest.fixture
def timetable_setup(icms):
    root, group, institution, structure, section, course = teaching_fixture(
        icms, "Scheduling", "timetable-owner"
    )
    with icms.client("timetable-owner") as owner:
        room = checked(
            owner.post(
                f"{root}/directory/room",
                json={"parent_id": structure["campus"]["id"], "name": "Learning studio"},
            ),
            201,
        )
        curriculum = checked(
            owner.post(
                f"{root}/teaching/curricula",
                json={
                    "regulation_id": structure["regulation"]["id"],
                    "title": "Data studies",
                    "expected_version": 0,
                    "courses": [{"course_id": course["id"]}],
                },
            ),
            201,
        )
        offering = checked(
            owner.post(
                f"{root}/teaching/offerings",
                json={
                    "section_id": section["id"],
                    "curriculum_id": curriculum["id"],
                    "course_id": course["id"],
                    "capacity": 3,
                },
            ),
            201,
        )
    period = {
        "offering_id": offering["id"],
        "room_id": room["id"],
        "session_date": "2026-11-05",
        "starts_at": "09:00",
        "ends_at": "10:00",
    }
    return root, group, institution, structure, section, room, period


def test_room_and_section_conflicts_calendar_and_cancellation(icms, timetable_setup):
    root, _, institution, structure, section, room, period = timetable_setup
    timetable = f"{root}/timetable"
    with icms.client("timetable-owner") as owner:
        alt_room = checked(
            owner.post(
                f"{root}/directory/room",
                json={"parent_id": structure["campus"]["id"], "name": "Quiet room"},
            ),
            201,
        )
        other_campus = checked(
            owner.post(
                f"{root}/directory/campus",
                json={"parent_id": institution["id"], "name": "Other campus"},
            ),
            201,
        )
        other_room = checked(
            owner.post(
                f"{root}/directory/room",
                json={"parent_id": other_campus["id"], "name": "Offsite room"},
            ),
            201,
        )
        assert checked(owner.get(f"{timetable}/sections/{section['id']}/rooms?q=studio")) == [
            {"id": room["id"], "name": room["name"]}
        ]
        for invalid in (
            {"session_date": "2026-06-30"},
            {"room_id": other_room["id"]},
            {"starts_at": "09:00:30"},
            {"ends_at": "09:00"},
            {"starts_at": "09:00+05:30"},
        ):
            checked(owner.post(f"{timetable}/sessions", json={**period, **invalid}), 422)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(owner.post, f"{timetable}/sessions", json=period) for _ in range(2)]
            first, second = (future.result() for future in futures)
        assert sorted([first.status_code, second.status_code]) == [201, 409]
        scheduled = (first if first.status_code == 201 else second).json()
        slot = f"{timetable}/sessions/{scheduled['id']}"
        checked(
            owner.post(
                f"{timetable}/sessions",
                json={**period, "room_id": alt_room["id"], "starts_at": "09:30", "ends_at": "11:30"},
            ),
            409,
        )
        adjacent = checked(
            owner.post(f"{timetable}/sessions", json={**period, "starts_at": "10:00", "ends_at": "11:00"}),
            201,
        )
        assert adjacent["status"] == "scheduled"

        section_b = checked(
            owner.post(
                f"{root}/directory/section",
                json={"parent_id": section["parent_id"], "name": "Section B"},
            ),
            201,
        )
        offering_list = checked(owner.get(f"{root}/teaching/sections/{section['id']}/offerings"))["items"]
        source = offering_list[0]
        offering_b = checked(
            owner.post(
                f"{root}/teaching/offerings",
                json={
                    "section_id": section_b["id"],
                    "curriculum_id": source["curriculum_id"],
                    "course_id": source["course"]["course_id"],
                    "capacity": 1,
                },
            ),
            201,
        )
        conflicting = {**period, "offering_id": offering_b["id"]}
        checked(owner.post(f"{timetable}/sessions", json=conflicting), 409)
        checked(owner.post(f"{timetable}/sessions", json={**conflicting, "room_id": alt_room["id"]}), 201)
        term = f"{root}/directory/semester/{section['parent_id']}"
        checked(owner.patch(term, json={"version": 1, "ends_on": "2026-11-04"}), 409)

        shifted = {key: val for key, val in period.items() if key != "offering_id"}
        checked(
            owner.patch(slot, json={**shifted, "starts_at": "10:30", "ends_at": "11:30", "version": 1}), 409
        )
        changed = checked(
            owner.patch(slot, json={**shifted, "starts_at": "08:00", "ends_at": "09:00", "version": 1})
        )
        assert changed["starts_at"] == "08:00:00" and changed["version"] == 2
        checked(owner.post(f"{slot}/cancel", json={"version": 1}), 409)
        assert checked(owner.post(f"{slot}/cancel", json={"version": 2}))["status"] == "cancelled"
        checked(
            owner.post(f"{timetable}/sessions", json={**period, "starts_at": "08:00", "ends_at": "09:00"}),
            201,
        )
        sessions = checked(owner.get(f"{timetable}/sections/{section['id']}/sessions"))["items"]
        assert [item["status"] for item in sessions].count("cancelled") == 1
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]


def test_attendance_roster_draft_finalize_and_scoping(icms, timetable_setup):
    root, group, institution, structure, section, _, period = timetable_setup
    timetable = f"{root}/timetable"
    offering_id = period["offering_id"]
    enrollment = f"{root}/teaching/offerings/{offering_id}/registrations"
    summary = f"{timetable}/offerings/{offering_id}/attendance-summary"
    students = [
        insert_placed_student(icms, group, institution["id"], section["id"], "timetable-owner", number)
        for number in ("DB-100", "DB-200", "DB-300")
    ]
    with icms.client("timetable-owner") as owner:
        icms.member(
            owner, root, "schedule-reader", ["academic.read"], "department", structure["department"]["id"]
        )
        icms.member(
            owner,
            root,
            "attendance-reader",
            ["academic.read", "attendance.read"],
            "department",
            structure["department"]["id"],
        )
        visit = checked(owner.post(f"{timetable}/sessions", json=period), 201)
        slot = f"{timetable}/sessions/{visit['id']}"
        attendance = f"{slot}/attendance"
        assert checked(owner.get(attendance))["students"] == []
        for student in students[:2]:
            checked(owner.put(f"{enrollment}/{student}", json={"registered": True}))
        earlier = checked(owner.get(attendance))
        assert earlier["status"] == "scheduled" and earlier["version"] == 1
        assert [(item["id"], item["mark"]) for item in earlier["students"]] == [
            (students[0], None),
            (students[1], None),
        ]
        marks = [
            {"student_id": student, "mark": mark} for student, mark in zip(students[:2], ("late", "present"))
        ]
        draft_request = {"version": 1, "marks": marks}
        with icms.client("schedule-reader") as reader:
            checked(reader.get(f"{timetable}/sections/{section['id']}/sessions"))
            checked(reader.get(attendance), 403)
            checked(reader.post(f"{timetable}/sessions", json=period), 403)
        with icms.client("attendance-reader") as reader:
            checked(reader.get(attendance))
            checked(reader.put(attendance, json=draft_request), 403)
        checked(owner.put(attendance, json={**draft_request, "marks": marks[:1]}), 409)
        checked(owner.put(attendance, json={**draft_request, "marks": [marks[0], marks[0]]}), 422)
        draft = checked(owner.put(attendance, json=draft_request))
        assert draft["status"] == "draft" and draft["version"] == 2
        assert checked(owner.get(summary))["items"] == []
        checked(owner.post(f"{slot}/cancel", json={"version": 2}), 409)

        checked(owner.put(f"{enrollment}/{students[1]}", json={"registered": False}))
        checked(owner.put(f"{enrollment}/{students[2]}", json={"registered": True}))
        assert [item["id"] for item in checked(owner.get(attendance))["students"]] == students[:2]
        checked(owner.put(attendance, json={**draft_request, "finalize": True}), 409)
        marks[0]["mark"] = "excused"
        final_request = {"version": 2, "marks": marks, "finalize": True}
        final = checked(owner.put(attendance, json=final_request))
        assert final["status"] == "finalized" and final["version"] == 3
        checked(owner.put(attendance, json={**final_request, "version": 3}), 409)

        next_visit = checked(
            owner.post(f"{timetable}/sessions", json={**period, "session_date": "2026-11-06"}), 201
        )
        next_sheet = checked(owner.get(f"{timetable}/sessions/{next_visit['id']}/attendance"))
        assert [item["id"] for item in next_sheet["students"]] == [students[0], students[2]]
        assert [
            (row["id"], row["present"], row["late"], row["absent"], row["excused"])
            for row in checked(owner.get(summary))["items"]
        ] == [(students[0], 0, 0, 0, 1), (students[1], 1, 0, 0, 0)]

        other_root, _ = icms.group("Other institute", "other-timetable-owner")
        with icms.client("other-timetable-owner") as outsider:
            checked(outsider.get(attendance), 404)
            checked(outsider.get(f"{other_root}/timetable/sessions/{visit['id']}/attendance"), 404)
        with Session(icms.app.state.engine) as session:
            for mutation in (update(Attendance).values(mark="absent"), delete(Attendance)):
                set_tenant(session, group)
                with pytest.raises(IntegrityError):
                    session.execute(mutation.where(Attendance.session_id == visit["id"]))
                session.rollback()
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.execute(
                    update(TeachingSession).where(TeachingSession.id == visit["id"]).values(finalized_at=None)
                )
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

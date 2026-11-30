from concurrent.futures import ThreadPoolExecutor
from datetime import date, time

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, uid
from backend.app.faculty.models import FacultyAllocation, FacultyMember
from backend.app.timetable.models import TeachingSession
from backend.tests.conftest import checked
from backend.tests.test_academics import academic_hierarchy
from backend.tests.test_assessments import OWNER, setup_assessment_offering


def test_faculty_allocations_protect_history_and_conflicting_sessions(icms):
    root, group, institution, section, first = setup_assessment_offering(icms)
    _, foreign_group = icms.group("Outside teaching group", "foreign-faculty-owner")
    faculty_url = f"{root}/faculty"
    sessions = f"{root}/timetable/sessions"
    with icms.client(OWNER) as owner:
        [department] = checked(owner.get(f"{faculty_url}/departments"))
        member = {
            "department_id": department["id"],
            "staff_number": "fac-42",
            "name": "Synthetic Faculty One",
        }
        lead = checked(owner.post(faculty_url, json=member), 201)
        assert lead["staff_number"] == "FAC-42"
        checked(owner.post(faculty_url, json=member), 409)
        assistant = checked(
            owner.post(
                faculty_url, json=member | {"staff_number": "FAC-43", "name": "Synthetic Faculty Two"}
            ),
            201,
        )
        assert checked(owner.get(faculty_url, params={"department_id": department["id"], "q": "fac-42"}))[
            "items"
        ] == [lead]
        other_institution = checked(
            owner.post(f"{root}/directory/institution", json={"name": "Other faculty college"}), 201
        )
        academic_hierarchy(owner, root, other_institution)
        [foreign_department] = checked(
            owner.get(f"{faculty_url}/departments", params={"q": other_institution["name"]})
        )
        outside_faculty = checked(
            owner.post(faculty_url, json=member | {"department_id": foreign_department["id"]}), 201
        )
        icms.member(
            owner,
            root,
            "outside-faculty-planner",
            ["academic.read", "academic.plan"],
            "institution",
            other_institution["id"],
        )
        icms.member(owner, root, "faculty-reader", ["academic.read"], "institution", institution)

        second_section = checked(
            owner.post(
                f"{root}/directory/section", json={"parent_id": section["parent_id"], "name": "Section B"}
            ),
            201,
        )
        [curriculum] = checked(owner.get(f"{root}/teaching/sections/{section['id']}/curricula"))["items"]
        second = checked(
            owner.post(
                f"{root}/teaching/offerings",
                json={
                    "section_id": second_section["id"],
                    "course_id": curriculum["courses"][0]["course_id"],
                    "curriculum_id": curriculum["id"],
                    "capacity": 15,
                },
            ),
            201,
        )["id"]
        urls = [f"{faculty_url}/offerings/{offering}" for offering in (first, second)]
        plan = {"faculty_id": lead["id"], "role": "lead", "starts_on": "2026-07-01", "ends_on": "2026-12-18"}
        checked(owner.post(urls[0], json=plan | {"starts_on": "2026-06-30"}), 422)
        checked(owner.post(urls[0], json=plan | {"faculty_id": outside_faculty["id"]}), 422)
        with icms.client("faculty-reader") as reader, icms.client("outside-faculty-planner") as outside:
            assert checked(reader.get(urls[0]))["items"] == []
            checked(reader.post(urls[0], json=plan), 403)
            checked(outside.get(urls[0]), 404)
            checked(outside.get(f"{urls[0]}/choices"), 404)
        assert {faculty["id"] for faculty in checked(owner.get(f"{urls[0]}/choices"))} == {
            lead["id"],
            assistant["id"],
        }
        assigned = checked(owner.post(urls[0], json=plan), 201)
        checked(owner.post(urls[0], json=plan | {"faculty_id": assistant["id"]}), 409)
        checked(
            owner.post(
                urls[0],
                json=plan | {"faculty_id": assistant["id"], "role": "assistant", "starts_on": "2026-11-11"},
            ),
            201,
        )
        rooms = [
            checked(
                owner.post(
                    f"{root}/directory/room",
                    json={"name": f"Faculty room {number}", "parent_id": section["campus_id"]},
                ),
                201,
            )["id"]
            for number in (1, 2)
        ]
        period = {"session_date": "2026-11-10", "starts_at": "09:00", "ends_at": "10:00"}
        bookings = [
            {"offering_id": offering, "room_id": room}
            for offering, room in zip((first, second), rooms, strict=True)
        ]
        original = checked(owner.post(sessions, json=period | bookings[0]), 201)
        assert original["faculty"] == [{"id": lead["id"], "name": lead["name"]}]
        adjacent = checked(owner.post(sessions, json=period | bookings[1]), 201)
        checked(owner.post(urls[1], json=plan), 409)
        move = {
            "room_id": rooms[1],
            "session_date": period["session_date"],
            "starts_at": "10:00",
            "ends_at": "11:00",
            "version": 1,
        }
        checked(owner.patch(f"{sessions}/{adjacent['id']}", json=move))
        later_allocation = checked(owner.post(urls[1], json=plan), 201)
        refused = owner.patch(
            f"{sessions}/{adjacent['id']}", json=move | {"starts_at": "09:15", "version": 2}
        )
        checked(refused, 409)
        assert lead["name"] in refused.text
        assert (
            checked(owner.get(f"{root}/timetable/sections/{second_section['id']}/sessions"))["items"][0][
                "faculty"
            ]
            == original["faculty"]
        )

        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.add(
                    TeachingSession(
                        id=uid(),
                        offering_id=second,
                        room_id=rooms[1],
                        session_date=date(2026, 11, 10),
                        starts_at=time(9, 15),
                        ends_at=time(9, 45),
                    )
                )
                session.flush()
            session.rollback()
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.execute(
                    update(FacultyAllocation)
                    .where(FacultyAllocation.id == assigned["id"])
                    .values(role="assistant")
                )
            session.rollback()
            if session.get_bind().dialect.name == "postgresql":
                set_tenant(session, foreign_group)
                assert session.get(FacultyMember, lead["id"]) is None
                assert session.get(FacultyAllocation, assigned["id"]) is None

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(
                pool.map(
                    lambda data: owner.post(sessions, json=period | data | {"session_date": "2026-11-14"}),
                    bookings,
                )
            )
        assert sorted(response.status_code for response in outcomes) == [201, 409]
        allocation_url = f"{urls[0]}/{assigned['id']}"
        reason = {"version": 1, "reason": "Teaching assignment adjusted for the final weeks"}
        checked(owner.post(f"{allocation_url}/cancel", json=reason), 409)
        checked(owner.post(f"{allocation_url}/end", json=reason | {"ends_on": "2026-11-09"}), 409)
        ended = checked(owner.post(f"{allocation_url}/end", json=reason | {"ends_on": "2026-11-18"}))
        assert ended["version"] == 2
        checked(
            owner.post(f"{urls[1]}/{later_allocation['id']}/end", json=reason | {"ends_on": "2026-11-18"})
        )
        checked(owner.post(urls[1], json=plan | {"starts_on": "2026-11-19"}), 201)
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

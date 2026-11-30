from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, utcnow
from backend.app.faculty.planning_models import FacultyPlanningPolicy
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, registration, setup_assessment_offering
from backend.tests.test_teaching import insert_placed_student


def test_availability_and_weekly_load_are_checked_under_the_institution_lock(icms):
    root, group, institution, old_section, _ = setup_assessment_offering(icms)
    _, other_group = icms.group("Other planning group", "outside-planning-owner")
    today = utcnow().date()
    monday = today + timedelta(days=7 - today.weekday())
    tuesday = monday + timedelta(days=1)
    wednesday = monday + timedelta(days=2)
    sunday = monday + timedelta(days=6)
    teaching = f"{root}/teaching"
    faculty_url = f"{root}/faculty"
    timetable = f"{root}/timetable/sessions"
    with icms.client(OWNER) as owner:
        [year] = checked(owner.get(f"{root}/directory/academic-year"))["items"]
        if (
            not date.fromisoformat(year["starts_on"])
            <= monday
            <= sunday
            <= date.fromisoformat(year["ends_on"])
        ):
            year = checked(
                owner.patch(
                    f"{root}/directory/academic-year/{year['id']}",
                    json={
                        "version": year["version"],
                        "starts_on": min(monday.isoformat(), year["starts_on"]),
                        "ends_on": max(sunday.isoformat(), year["ends_on"]),
                    },
                )
            )
        term = checked(
            owner.post(
                f"{root}/directory/semester",
                json={
                    "parent_id": year["id"],
                    "name": "Planning fixture term",
                    "starts_on": monday.isoformat(),
                    "ends_on": sunday.isoformat(),
                },
            ),
            201,
        )
        [curriculum] = checked(owner.get(f"{teaching}/sections/{old_section['id']}/curricula"))["items"]
        sections, offerings = [], []
        for title in ("Planning A", "Planning B"):
            section = checked(
                owner.post(f"{root}/directory/section", json={"parent_id": term["id"], "name": title}), 201
            )
            sections.append(section)
            offering = checked(
                owner.post(
                    f"{teaching}/offerings",
                    json={
                        "section_id": section["id"],
                        "course_id": curriculum["courses"][0]["course_id"],
                        "curriculum_id": curriculum["id"],
                        "capacity": 10,
                    },
                ),
                201,
            )
            offerings.append(offering["id"])
        pupil = insert_placed_student(icms, group, institution, sections[0]["id"], OWNER, "LOAD-100")
        registration(owner, root, offerings[0], pupil)
        [department] = checked(owner.get(f"{faculty_url}/departments"))
        faculty = checked(
            owner.post(
                faculty_url,
                json={
                    "department_id": department["id"],
                    "staff_number": "W-001",
                    "name": "Faculty Planning Example",
                },
            ),
            201,
        )
        base = f"{faculty_url}/{faculty['id']}"
        policy_path = f"{base}/planning"
        assert checked(owner.get(policy_path)) is None
        allocation = {
            "faculty_id": faculty["id"],
            "role": "lead",
            "starts_on": monday.isoformat(),
            "ends_on": sunday.isoformat(),
        }
        checked(owner.post(f"{faculty_url}/offerings/{offerings[0]}", json=allocation), 201)
        room = checked(
            owner.post(
                f"{root}/directory/room",
                json={"parent_id": old_section["campus_id"], "name": "Weekly workload room"},
            ),
            201,
        )
        period = {"offering_id": offerings[0], "room_id": room["id"], "session_date": monday.isoformat()}
        first = checked(owner.post(timetable, json=period | {"starts_at": "09:00", "ends_at": "09:30"}), 201)
        window = {"weekday": 0, "starts_at": "09:00", "ends_at": "12:00"}
        rules = {
            "expected_version": 0,
            "weekly_minutes_limit": 90,
            "weekly_windows": [window],
            "unavailable_dates": [{"starts_on": tuesday.isoformat(), "ends_on": tuesday.isoformat()}],
        }
        checked(owner.post(policy_path, json=rules | {"weekly_minutes_limit": 29}), 409)
        checked(owner.post(policy_path, json=rules | {"weekly_windows": [window | {"weekday": 1}]}), 409)
        checked(owner.post(policy_path, json=rules | {"weekly_windows": [window, window]}), 422)
        published = checked(
            owner.post(policy_path, json=rules | {"weekly_windows": [window, window | {"weekday": 1}]}), 201
        )
        assert published["version"] == 1 and published["weekly_minutes_limit"] == 90
        checked(owner.post(policy_path, json=rules), 409)
        icms.member(owner, root, "workload-reader", ["academic.read"], "institution", institution)
        with icms.client("workload-reader") as reader:
            checked(reader.post(policy_path, json=rules | {"expected_version": 1}), 403)
            assert checked(reader.get(policy_path)) == published
        with icms.client("outside-planning-owner") as other:
            checked(other.get(policy_path), 404)

        early = {"starts_at": "09:30", "ends_at": "10:30"}
        later = {"starts_at": "10:30", "ends_at": "11:30"}
        for unavailable in (tuesday, wednesday):
            response = owner.post(timetable, json=period | early | {"session_date": unavailable.isoformat()})
            checked(response, 409)
            assert "unavailable for teaching" in response.text
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda pair: owner.post(timetable, json=period | pair), [early, later]))
        assert sorted(result.status_code for result in results) == [201, 409]
        winner = next(result.json() for result in results if result.status_code == 201)
        assert "teaching limit" in next(result.text for result in results if result.status_code == 409)
        report_url = f"{base}/workload?week_of={wednesday.isoformat()}"
        workload = checked(owner.get(report_url))
        assert workload == {
            "starts_on": monday.isoformat(),
            "ends_on": sunday.isoformat(),
            "session_count": 2,
            "scheduled_minutes": 90,
            "finalized_minutes": 0,
            "weekly_minutes_limit": 90,
        }
        same_window = early if winner["starts_at"][:5] == early["starts_at"] else later
        checked(
            owner.patch(
                f"{timetable}/{winner['id']}",
                json=same_window
                | {
                    "room_id": room["id"],
                    "session_date": monday.isoformat(),
                    "version": 1,
                },
            )
        )
        checked(
            owner.put(
                f"{timetable}/{first['id']}/attendance",
                json={
                    "version": 1,
                    "finalize": True,
                    "marks": [{"student_id": pupil, "mark": "present"}],
                },
            )
        )
        assert checked(owner.get(report_url))["finalized_minutes"] == 30
        checked(owner.post(f"{timetable}/{winner['id']}/cancel", json={"version": 2}))
        assert checked(owner.get(report_url))["scheduled_minutes"] == 30

        checked(
            owner.post(
                timetable,
                json=period | later | {"offering_id": offerings[1], "session_date": wednesday.isoformat()},
            ),
            201,
        )
        checked(owner.post(f"{faculty_url}/offerings/{offerings[1]}", json=allocation), 409)
        revision = checked(
            owner.post(policy_path, json={"expected_version": 1, "weekly_minutes_limit": 90}), 201
        )
        assert revision["version"] == 2
        checked(owner.post(f"{faculty_url}/offerings/{offerings[1]}", json=allocation), 201)
        assert checked(owner.get(report_url))["scheduled_minutes"] == 90
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

    with Session(icms.app.state.engine) as session:
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.execute(
                update(FacultyPlanningPolicy)
                .where(FacultyPlanningPolicy.faculty_id == faculty["id"])
                .values(weekly_minutes_limit=5)
            )
        session.rollback()
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, other_group)
            assert (
                session.scalars(
                    select(FacultyPlanningPolicy).where(FacultyPlanningPolicy.faculty_id == faculty["id"])
                ).all()
                == []
            )

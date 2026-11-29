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


def test_finalized_attendance_correction_requires_independent_approval(icms, timetable_setup):
    root, group, institution, _, section, _, period = timetable_setup
    institution_id = institution["id"]
    timetable = f"{root}/timetable"
    offering_id = period["offering_id"]
    student = insert_placed_student(icms, group, institution_id, section["id"], "timetable-owner", "DB-100")
    enrollment = f"{root}/teaching/offerings/{offering_id}/registrations/{student}"
    summary = f"{timetable}/offerings/{offering_id}/attendance-summary"
    body = {
        "student_id": student,
        "expected_mark": "absent",
        "requested_mark": "present",
        "reason": "The session sign-in sheet confirms presence.",
    }
    decision = {"action": "approve", "reason": "Checked attendance record", "version": 1}
    reviewers = ["approval.read", "approval.decide", "attendance.read"]
    with icms.client("timetable-owner") as owner:
        visit = checked(owner.post(f"{timetable}/sessions", json=period), 201)
        slot = f"{timetable}/sessions/{visit['id']}"
        corrections = f"{slot}/attendance-corrections"
        checked(owner.post(corrections, json=body), 409)
        checked(owner.put(enrollment, json={"registered": True}))
        checked(
            owner.put(
                f"{slot}/attendance",
                json={"version": 1, "marks": [{"student_id": student, "mark": "absent"}], "finalize": True},
            )
        )
        checked(owner.post(corrections, json=body), 409)

        _, blind_role, _ = icms.member(
            owner, root, "approval-only", ["approval.read", "approval.decide"], "institution", institution_id
        )
        for username in ("attendance-first", "attendance-final"):
            icms.member(owner, root, username, reviewers, "institution", institution_id)
        template = {
            "key": "attendance-correction",
            "name": "Attendance correction",
            "expected_version": 0,
            "stages": [{"label": label} for label in ("Review", "Final approval")],
        }
        checked(
            owner.post(
                f"{root}/approvals/templates",
                json={**template, "stages": [{"label": "Review", "role_id": blind_role["id"]}]},
            ),
            422,
        )
        checked(owner.post(f"{root}/approvals/templates", json=template), 201)
        checked(
            owner.post(
                f"{root}/approvals",
                json={"institution_id": institution_id, "template_key": template["key"], "title": "Unlinked"},
            ),
            422,
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(owner.post, corrections, json=body) for _ in range(2)]
            responses = [future.result() for future in futures]
        assert sorted(response.status_code for response in responses) == [201, 409]
        submitted = next(response.json() for response in responses if response.status_code == 201)
        assert submitted["status"] == "pending"
        url = f"{root}/approvals/{submitted['approval_id']}"
        assert checked(owner.get(url))["actions"] == ["cancel"]
        checked(owner.post(f"{url}/decisions", json=decision), 403)
        assert checked(owner.get(summary))["items"][0]["absent"] == 1

        with icms.client("approval-only") as blind:
            data = checked(blind.get(url))
            assert data["attendance_correction"] is None and data["actions"] == []
            checked(blind.post(f"{url}/decisions", json=decision), 403)
        with icms.client("attendance-first") as first:
            detail = checked(first.get(url))
            assert detail["attendance_correction"]["reason"] == body["reason"]
            checked(first.post(f"{url}/decisions", json=decision), 204)
            assert checked(first.get(url))["status"] == "pending"
            checked(first.post(f"{url}/decisions", json={**decision, "version": 2}), 403)
        assert checked(owner.get(f"{slot}/attendance"))["students"][0]["mark"] == "absent"
        with icms.client("attendance-final") as final:
            checked(final.post(f"{url}/decisions", json={**decision, "version": 2}), 204)
        assert checked(owner.get(f"{slot}/attendance"))["students"][0]["mark"] == "present"
        counts = checked(owner.get(summary))["items"][0]
        assert counts["present"] == 1 and counts["absent"] == 0
        checked(owner.post(corrections, json=body), 409)

        requested_late = checked(
            owner.post(corrections, json={**body, "expected_mark": "present", "requested_mark": "late"}),
            201,
        )
        with icms.client("attendance-final") as final:
            checked(
                final.post(
                    f"{root}/approvals/{requested_late['approval_id']}/decisions",
                    json={**decision, "action": "reject"},
                ),
                204,
            )
        assert [item["status"] for item in checked(owner.get(corrections))["items"]] == [
            "rejected",
            "approved",
        ]
        assert checked(owner.get(f"{slot}/attendance"))["students"][0]["mark"] == "present"
        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            assert session.get(Attendance, (visit["id"], student)).mark == "absent"
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]


def test_eligibility_threshold_excused_late_and_shortage_filter(icms, timetable_setup):
    root, group, institution, _, section, _, period = timetable_setup
    timetable = f"{root}/timetable"
    offering_id = period["offering_id"]
    enrollment = f"{root}/teaching/offerings/{offering_id}/registrations"
    reports = f"{timetable}/offerings/{offering_id}/attendance-eligibility"
    policy = f"{timetable}/offerings/{offering_id}/attendance-policy"
    a, b, c = [
        insert_placed_student(icms, group, institution["id"], section["id"], "timetable-owner", number)
        for number in ("DB-100", "DB-200", "DB-300")
    ]

    def set_registration(client, student, registered):
        checked(client.put(f"{enrollment}/{student}", json={"registered": registered}))

    def record(client, date, marks, *, finalize=True):
        visit = checked(client.post(f"{timetable}/sessions", json={**period, "session_date": date}), 201)
        checked(
            client.put(
                f"{timetable}/sessions/{visit['id']}/attendance",
                json={
                    "version": 1,
                    "marks": [{"student_id": student, "mark": mark} for student, mark in marks.items()],
                    "finalize": finalize,
                },
            )
        )

    def rows(client, url=reports):
        return {row["id"]: row for row in checked(client.get(url))["items"]}

    with icms.client("timetable-owner") as owner:
        set_registration(owner, a, True)
        set_registration(owner, b, True)
        record(owner, "2026-11-05", {a: "present", b: "excused"})
        set_registration(owner, b, False)
        record(owner, "2026-11-06", {a: "late"})
        set_registration(owner, b, True)
        set_registration(owner, c, True)
        record(owner, "2026-11-07", {a: "absent", b: "present", c: "present"}, finalize=False)
        assert checked(owner.get(reports))["policy"] is None
        assert {item["status"] for item in rows(owner).values()} == {"unconfigured"}

        body = {"version": 0, "minimum_percent": "50.00", "late_as_present": False, "excused_in_total": False}
        checked(owner.put(policy, json=body | {"minimum_percent": "50.001"}), 422)
        icms.member(
            owner, root, "attendance-report-viewer", ["attendance.read"], "institution", institution["id"]
        )
        with icms.client("attendance-report-viewer") as reader:
            checked(reader.get(reports))
            checked(reader.put(policy, json=body), 403)
        first = checked(owner.put(policy, json=body))
        assert first == {
            "version": 1,
            "minimum_percent": "50.00",
            "late_as_present": False,
            "excused_in_total": False,
        }
        initial = rows(owner)
        assert (initial[a]["status"], initial[a]["rate_percent"]) == ("eligible", "50.00")
        assert (initial[b]["status"], initial[b]["rate_percent"]) == ("no_sessions", None)
        assert initial[c]["present"] == 0 and initial[c]["status"] == "no_sessions"
        assert rows(owner, reports + "?shortages_only=true") == {}

        second = body | {"version": 1, "minimum_percent": "50.01", "excused_in_total": True}
        checked(owner.put(policy, json=body), 409)
        checked(owner.put(policy, json=second))
        shortages = rows(owner, reports + "?shortages_only=true")
        assert set(shortages) == {a, b} and shortages[b]["rate_percent"] == "0.00"
        checked(owner.put(policy, json=second | {"version": 2, "late_as_present": True}))
        assert rows(owner)[a]["rate_percent"] == "100.00"
        assert set(rows(owner, reports + "?shortages_only=true")) == {b}
        set_registration(owner, b, False)
        assert rows(owner)[b]["status"] == "withdrawn"
        assert rows(owner, reports + "?shortages_only=true") == {}
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

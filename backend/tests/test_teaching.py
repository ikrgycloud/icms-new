from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.admissions.models import Application, Student
from backend.app.core.database import set_tenant, uid
from backend.app.identity.models import User
from backend.app.teaching.models import CurriculumCourse
from backend.tests.conftest import checked
from backend.tests.test_academics import academic_hierarchy


def section_for(client, root, year):
    term = checked(
        client.post(
            f"{root}/directory/semester",
            json={
                "parent_id": year["id"],
                "name": "Semester 1",
                "starts_on": "2026-07-01",
                "ends_on": "2026-12-18",
            },
        ),
        201,
    )
    return checked(
        client.post(
            f"{root}/directory/section",
            json={
                "parent_id": term["id"],
                "name": "Section A",
            },
        ),
        201,
    )


def insert_placed_student(icms, group, institution, section, username, number):
    with Session(icms.app.state.engine, expire_on_commit=False) as session:
        set_tenant(session, group)
        owner_id = session.scalar(select(User.id).where(User.group_id == group, User.username == username))
        applicant = Application(
            id=uid(),
            group_id=group,
            institution_id=institution,
            created_by=owner_id,
            applicant_name=number,
            email=f"{number.lower()}@example.com",
            intake="2026–27",
            status="enrolled",
        )
        session.add(applicant)
        session.flush()
        student = Student(
            id=uid(),
            group_id=group,
            institution_id=institution,
            application_id=applicant.id,
            initial_section_id=section,
            registration_number=number,
        )
        session.add(student)
        session.commit()
        return student.id


def teaching_fixture(icms, group_name, username):
    root, group_id = icms.group(group_name, username)
    with icms.client(username) as owner:
        institution = checked(owner.post(f"{root}/directory/institution", json={"name": "College"}), 201)
        structure = academic_hierarchy(owner, root, institution)
        section = section_for(owner, root, structure["year"])
        course = checked(
            owner.post(
                f"{root}/directory/course",
                json={
                    "parent_id": structure["program"]["id"],
                    "name": "Data modelling",
                    "code": "DB300",
                    "credits": "3.25",
                },
            ),
            201,
        )
    return root, group_id, institution, structure, section, course


def test_publication_preserves_revision_and_enforces_regulation_and_scope(icms):
    root, group_id, institution, structure, section, course = teaching_fixture(icms, "Aster", "aster-owner")
    foreign, _, _, foreign_structure, foreign_section, foreign_course = teaching_fixture(
        icms, "Elsewhere", "other-owner"
    )
    base = f"{root}/teaching"
    with icms.client("aster-owner") as owner, icms.client("other-owner") as other:
        regulation_id = structure["regulation"]["id"]
        body = {
            "title": "Current curriculum",
            "expected_version": 0,
            "regulation_id": regulation_id,
            "courses": [{"course_id": course["id"], "required": False}],
        }
        checked(owner.post(f"{base}/curricula", json=body | {"courses": body["courses"] * 2}), 422)
        checked(
            owner.post(f"{base}/curricula", json=body | {"courses": [{"course_id": foreign_course["id"]}]}),
            422,
        )
        first = checked(owner.post(f"{base}/curricula", json=body), 201)
        assert first["courses"][0]["credits"] == "3.25"
        assert first["courses"][0]["required"] is False
        checked(owner.post(f"{base}/curricula", json=body), 409)
        checked(
            owner.patch(f"{root}/directory/course/{course['id']}", json={"version": 1, "credits": "4.50"})
        )
        second = checked(owner.post(f"{base}/curricula", json=body | {"expected_version": 1}), 201)
        assert second["courses"][0]["credits"] == "4.50"
        assert checked(owner.get(f"{base}/curricula?regulation_id={regulation_id}"))["items"] == [
            second,
            first,
        ]

        offer_data = {
            "section_id": section["id"],
            "curriculum_id": first["id"],
            "course_id": course["id"],
            "capacity": 1,
        }
        checked(owner.post(f"{base}/offerings", json=offer_data | {"section_id": foreign_section["id"]}), 404)
        outsider_version = checked(
            other.post(
                f"{foreign}/teaching/curricula",
                json=body
                | {
                    "regulation_id": foreign_structure["regulation"]["id"],
                    "courses": [{"course_id": foreign_course["id"]}],
                },
            ),
            201,
        )
        checked(
            owner.post(
                f"{base}/offerings",
                json=offer_data
                | {
                    "curriculum_id": outsider_version["id"],
                    "course_id": foreign_course["id"],
                },
            ),
            422,
        )
        offering = checked(owner.post(f"{base}/offerings", json=offer_data), 201)
        assert offering["course"]["credits"] == "3.25"
        checked(owner.post(f"{base}/offerings", json=offer_data | {"curriculum_id": second["id"]}), 409)

        icms.member(owner, root, "reader", ["academic.read"], "institution", institution["id"])
        with icms.client("reader") as reader:
            assert checked(reader.get(f"{base}/sections/{section['id']}/offerings"))["items"] == [offering]
            checked(reader.post(f"{base}/curricula", json=body | {"expected_version": 2}), 403)
            checked(reader.get(f"{base}/offerings/{offering['id']}/registrations"), 403)
            checked(reader.get(f"{foreign}/teaching/choices/section"), 404)

        extra = checked(
            owner.post(
                f"{root}/directory/course",
                json={
                    "parent_id": structure["program"]["id"],
                    "name": "Software design",
                    "code": "SD310",
                    "credits": "2",
                },
            ),
            201,
        )
        mutations = (
            update(CurriculumCourse).where(CurriculumCourse.curriculum_id == first["id"]).values(credits=1),
            insert(CurriculumCourse).values(
                curriculum_id=first["id"],
                course_id=extra["id"],
                code="SD310",
                name="Software design",
                credits=2,
            ),
        )
        with Session(icms.app.state.engine) as session:
            for mutation in mutations:
                set_tenant(session, group_id)
                with pytest.raises(IntegrityError):
                    session.execute(mutation)
                session.rollback()
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]


def test_concurrent_course_registration_and_withdrawal(icms):
    root, group, institution, structure, section, course = teaching_fixture(
        icms, "Rosters", "registrar-owner"
    )
    base = f"{root}/teaching"
    with icms.client("registrar-owner") as owner:
        other_section = checked(
            owner.post(
                f"{root}/directory/section",
                json={
                    "parent_id": section["parent_id"],
                    "name": "Section B",
                },
            ),
            201,
        )
        curriculum = checked(
            owner.post(
                f"{base}/curricula",
                json={
                    "regulation_id": structure["regulation"]["id"],
                    "title": "Courses",
                    "expected_version": 0,
                    "courses": [{"course_id": course["id"]}],
                },
            ),
            201,
        )
        offering = checked(
            owner.post(
                f"{base}/offerings",
                json={
                    "section_id": section["id"],
                    "curriculum_id": curriculum["id"],
                    "course_id": course["id"],
                    "capacity": 1,
                },
            ),
            201,
        )
        reg = f"{base}/offerings/{offering['id']}/registrations"
        two_students = [
            insert_placed_student(icms, group, institution["id"], section["id"], "registrar-owner", number)
            for number in ("APP-100", "APP-200")
        ]
        outsider = insert_placed_student(
            icms, group, institution["id"], other_section["id"], "registrar-owner", "APP-300"
        )
        checked(owner.put(f"{reg}/{outsider}", json={"registered": True}), 404)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda student: owner.put(f"{reg}/{student}", json={"registered": True}), two_students
                )
            )
        assert sorted(result.status_code for result in results) == [200, 409]
        winner, waiting = two_students if results[0].status_code == 200 else reversed(two_students)
        checked(owner.put(f"{reg}/{winner}", json={"registered": True}))
        checked(
            owner.patch(
                f"{base}/offerings/{offering['id']}",
                json={
                    "version": 1,
                    "capacity": 1,
                    "registration_open": False,
                },
            )
        )
        assert checked(owner.put(f"{reg}/{winner}", json={"registered": False}))["withdrawn_at"]
        checked(owner.put(f"{reg}/{waiting}", json={"registered": True}), 409)
        checked(
            owner.patch(
                f"{base}/offerings/{offering['id']}",
                json={
                    "version": 2,
                    "capacity": 1,
                    "registration_open": True,
                },
            )
        )
        checked(owner.put(f"{reg}/{waiting}", json={"registered": True}))
        roster = checked(owner.get(reg))["items"]
        assert len(roster) == 2 and len([r for r in roster if r["withdrawn_at"] is None]) == 1
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, utcnow
from backend.app.teaching.models import Registration
from backend.app.teaching.prerequisites import CurriculumPrerequisite
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, TEMPLATE, registration, setup_assessment_offering
from backend.tests.test_course_results import publish_assessment
from backend.tests.test_progression import prepare_results
from backend.tests.test_teaching import insert_placed_student


def test_versioned_prerequisites_require_a_published_pass_in_scope(icms):
    root, group, institution, section, foundation_offering = setup_assessment_offering(icms)
    foreign_root, foreign_group = icms.group("Other prerequisites group", "outside-course-owner")
    passed, failed = [
        insert_placed_student(icms, group, institution, section["id"], OWNER, f"PRE-{i}") for i in (1, 2)
    ]
    with icms.client(OWNER) as owner:
        foundation = checked(owner.get(f"{root}/directory/course"))["items"][0]
        advanced = checked(
            owner.post(
                f"{root}/directory/course",
                json={
                    "parent_id": foundation["parent_id"],
                    "name": "Advanced Databases",
                    "code": "DB401",
                    "credits": "4",
                },
            ),
            201,
        )
        current = checked(owner.get(f"{root}/teaching/sections/{section['id']}/curricula"))["items"][0]
        foundation_choice = {"course_id": foundation["id"]}
        advanced_choice = {"course_id": advanced["id"], "prerequisite_course_ids": [foundation["id"]]}
        body = {
            "regulation_id": current["regulation_id"],
            "title": "Database progression",
            "expected_version": 1,
        }
        publish = f"{root}/teaching/curricula"
        for invalid_courses in [
            [advanced_choice],
            [
                foundation_choice,
                advanced_choice | {"prerequisite_course_ids": [foundation["id"], foundation["id"]]},
            ],
            [foundation_choice, advanced_choice | {"prerequisite_course_ids": [advanced["id"]]}],
            [foundation_choice | {"prerequisite_course_ids": [advanced["id"]]}, advanced_choice],
        ]:
            checked(owner.post(publish, json=body | {"courses": invalid_courses}), 422)
        assert current["prerequisites"] == []
        curriculum = checked(
            owner.post(publish, json=body | {"courses": [foundation_choice, advanced_choice]}), 201
        )
        assert curriculum["version"] == 2
        assert curriculum["prerequisites"] == [
            {
                "course_id": advanced["id"],
                "prerequisite_course_id": foundation["id"],
                "prerequisite_code": "DB300",
                "prerequisite_name": foundation["name"],
            }
        ]
        offering_data = {
            "section_id": section["id"],
            "curriculum_id": curriculum["id"],
            "course_id": advanced["id"],
            "capacity": 5,
        }
        advanced_offering = checked(owner.post(f"{root}/teaching/offerings", json=offering_data), 201)
        assert advanced_offering["prerequisites"] == curriculum["prerequisites"]
        url = f"{root}/teaching/offerings/{advanced_offering['id']}"
        for student in (passed, failed):
            registration(owner, root, foundation_offering, student)
        assert checked(owner.get(f"{url}/students")) == []
        response = owner.put(f"{url}/registrations/{passed}", json={"registered": True})
        checked(response, 409)
        assert "DB300" in response.text
        owners_review = ["approval.read", "approval.decide", "assessment.read"]
        icms.member(
            owner,
            root,
            "prerequisite-verifier",
            owners_review + ["assessment.verify"],
            "institution",
            institution,
        )
        icms.member(owner, root, "prerequisite-approver", owners_review, "institution", institution)
        icms.member(owner, root, "prerequisite-registrar", ["academic.register"], "institution", institution)
        checked(owner.post(f"{root}/approvals/templates", json=TEMPLATE), 201)
        with (
            icms.client("prerequisite-verifier") as verifier,
            icms.client("prerequisite-approver") as approver,
        ):
            assessment = publish_assessment(
                owner,
                verifier,
                approver,
                root,
                foundation_offering,
                "Required course assessment",
                "100",
                {passed: "86", failed: "45"},
            )
            assert checked(owner.get(f"{url}/students")) == []
            prepare_results(owner, approver, root, foundation_offering, assessment)
        with icms.client("prerequisite-registrar") as registrar:
            assert [item["id"] for item in checked(registrar.get(f"{url}/students"))] == [passed]
            registration(registrar, root, advanced_offering["id"], passed)
            checked(registrar.put(f"{url}/registrations/{failed}", json={"registered": True}), 409)
        with icms.client("outside-course-owner") as outsider:
            checked(outsider.get(f"{url}/students"), 404)
            checked(
                outsider.get(f"{foreign_root}/teaching/offerings/{advanced_offering['id']}/students"), 404
            )

        later = checked(
            owner.post(
                publish,
                json=body
                | {"expected_version": 2, "courses": [foundation_choice, {"course_id": advanced["id"]}]},
            ),
            201,
        )
        another_section = checked(
            owner.post(
                f"{root}/directory/section",
                json={"parent_id": section["parent_id"], "name": "Another section"},
            ),
            201,
        )
        another_student = insert_placed_student(
            icms, group, institution, another_section["id"], OWNER, "PRE-3"
        )
        other_offering = checked(
            owner.post(
                f"{root}/teaching/offerings",
                json=offering_data
                | {
                    "section_id": another_section["id"],
                    "curriculum_id": later["id"],
                },
            ),
            201,
        )
        registration(owner, root, other_offering["id"], another_student)
        checked(owner.put(f"{url}/registrations/{failed}", json={"registered": True}), 409)
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

    with Session(icms.app.state.engine) as session:
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.add(
                Registration(student_id=failed, offering_id=advanced_offering["id"], registered_at=utcnow())
            )
            session.flush()
        session.rollback()
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.execute(
                update(CurriculumPrerequisite)
                .where(CurriculumPrerequisite.curriculum_id == curriculum["id"])
                .values(prerequisite_course_id=advanced["id"])
            )
        session.rollback()
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, foreign_group)
            assert (
                session.get(CurriculumPrerequisite, (curriculum["id"], advanced["id"], foundation["id"]))
                is None
            )

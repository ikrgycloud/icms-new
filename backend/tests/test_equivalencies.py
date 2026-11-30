import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, utcnow
from backend.app.teaching.equivalencies import CurriculumEquivalency
from backend.tests.conftest import checked
from backend.tests.test_academics import academic_hierarchy
from backend.tests.test_assessments import OWNER, TEMPLATE, registration, setup_assessment_offering
from backend.tests.test_course_results import publish_assessment
from backend.tests.test_progression import prepare_results, template
from backend.tests.test_teaching import insert_placed_student


def test_course_equivalency_uses_published_results_and_preserves_original_history(icms):
    root, group, institution, section, earlier_offering = setup_assessment_offering(icms)
    _, foreign_group = icms.group("Separate equivalency group", "outside-equivalency-owner")
    student = insert_placed_student(icms, group, institution, section["id"], OWNER, "EQ-101")
    teaching = f"{root}/teaching"
    graduation = f"{root}/students/{student}/graduation"
    with icms.client(OWNER) as owner:
        earlier = checked(owner.get(f"{root}/directory/course"))["items"][0]

        def create_course(program, name, code):
            return checked(
                owner.post(
                    f"{root}/directory/course",
                    json={
                        "parent_id": program,
                        "name": name,
                        "code": code,
                        "credits": "3.00",
                    },
                ),
                201,
            )

        replacement = create_course(earlier["parent_id"], "Revised Database Modelling", "DB310")
        advanced = create_course(earlier["parent_id"], "Advanced Databases", "DB410")
        another = checked(
            owner.post(f"{root}/directory/institution", json={"name": "Separate curriculum college"}), 201
        )
        other_structure = academic_hierarchy(owner, root, another)
        foreign_course = create_course(other_structure["program"]["id"], "Unrelated Databases", "DB200")
        origin = checked(owner.get(f"{teaching}/sections/{section['id']}/curricula"))["items"][0]
        regulation_id = origin["regulation_id"]
        checked(owner.patch(f"{root}/directory/course/{earlier['id']}", json={"version": 1, "active": False}))
        catalog = checked(
            owner.get(f"{teaching}/equivalency-catalog", params={"regulation_id": regulation_id})
        )["items"]
        assert earlier["id"] in {course["id"] for course in catalog}
        assert foreign_course["id"] not in {course["id"] for course in catalog}
        assert origin["equivalencies"] == []
        rule = {"source_course_id": earlier["id"], "target_course_id": replacement["id"]}
        body = {
            "regulation_id": regulation_id,
            "title": "Updated database curriculum",
            "expected_version": 1,
            "courses": [
                {"course_id": replacement["id"]},
                {
                    "course_id": advanced["id"],
                    "prerequisite_course_ids": [replacement["id"]],
                    "required": False,
                },
            ],
        }
        for invalid in (
            [rule, rule | {"target_course_id": advanced["id"]}],
            [rule | {"source_course_id": foreign_course["id"]}],
            [rule | {"source_course_id": advanced["id"]}],
            [rule | {"target_course_id": earlier["id"]}],
        ):
            checked(owner.post(f"{teaching}/curricula", json=body | {"equivalencies": invalid}), 422)
        revision = checked(owner.post(f"{teaching}/curricula", json=body | {"equivalencies": [rule]}), 201)
        published = revision["equivalencies"]
        assert len(published) == 1 and published[0]["source_code"] == "DB300"
        advanced_offer = checked(
            owner.post(
                f"{teaching}/offerings",
                json={
                    "section_id": section["id"],
                    "curriculum_id": revision["id"],
                    "course_id": advanced["id"],
                    "capacity": 2,
                },
            ),
            201,
        )
        assert advanced_offer["equivalencies"] == published
        advanced_url = f"{teaching}/offerings/{advanced_offer['id']}"
        advanced_registration = f"{advanced_url}/registrations/{student}"
        registration(owner, root, earlier_offering, student)
        checked(owner.put(advanced_registration, json={"registered": True}), 409)
        readers = ["approval.read", "approval.decide", "assessment.read", "graduation.read"]
        icms.member(
            owner, root, "equivalency-verifier", readers + ["assessment.verify"], "institution", institution
        )
        icms.member(owner, root, "equivalency-approver", readers, "institution", institution)
        icms.member(
            owner,
            root,
            "outside-equivalency-planner",
            ["academic.plan", "academic.read"],
            "institution",
            another["id"],
        )
        with icms.client("outside-equivalency-planner") as outsider:
            checked(
                outsider.get(f"{teaching}/equivalency-catalog", params={"regulation_id": regulation_id}), 404
            )
        checked(owner.post(f"{root}/approvals/templates", json=TEMPLATE), 201)
        template(owner, root, "graduation")
        checked(
            owner.put(
                f"{graduation}/policy",
                json={
                    "version": 0,
                    "minimum_credits": "3.00",
                    "credential": "Database Diploma",
                    "curriculum_id": revision["id"],
                },
            )
        )
        assert checked(owner.get(graduation))["eligibility"]["missing_required_codes"] == ["DB310"]
        with icms.client("equivalency-verifier") as verifier, icms.client("equivalency-approver") as approver:
            component = publish_assessment(
                owner,
                verifier,
                approver,
                root,
                earlier_offering,
                "Source-course result",
                "100",
                {student: "88"},
            )
            assert checked(owner.get(f"{advanced_url}/students")) == []
            prepare_results(owner, approver, root, earlier_offering, component)
        assert [row["id"] for row in checked(owner.get(f"{advanced_url}/students"))] == [student]
        checked(owner.put(advanced_registration, json={"registered": True}))
        eligibility = checked(owner.get(graduation))["eligibility"]
        assert eligibility["eligible"] and eligibility["earned_credits"] == "3.00"
        [evidence] = eligibility["courses"]
        assert evidence["course_id"] == replacement["id"] and evidence["equivalent_course_code"] == "DB300"
        assert evidence["equivalent_course_id"] == earlier["id"]
        award = checked(
            owner.post(
                f"{graduation}/requests",
                json={
                    "policy_version": 1,
                    "award_date": utcnow().date().isoformat(),
                },
            ),
            201,
        )
        assert award["courses"] == [evidence]
        history = checked(owner.get(f"{root}/students/{student}/academic-history"))
        assert history["earned_credits"] == "3.25"
        assert [item["code"] for item in history["items"] if item["outcome"] == "passed"] == ["DB300"]
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

    with Session(icms.app.state.engine) as session:
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.execute(
                update(CurriculumEquivalency)
                .where(CurriculumEquivalency.curriculum_id == revision["id"])
                .values(target_course_id=advanced["id"])
            )
        session.rollback()
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, foreign_group)
            assert session.get(CurriculumEquivalency, (revision["id"], earlier["id"])) is None

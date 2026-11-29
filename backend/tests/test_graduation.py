from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, utcnow
from backend.app.graduation.models import Graduation, GraduationPolicy
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, TEMPLATE, registration, setup_assessment_offering
from backend.tests.test_course_results import APPROVE, publish_assessment
from backend.tests.test_progression import create_section, prepare_results, template
from backend.tests.test_teaching import insert_placed_student


def test_graduation_uses_published_credit_evidence_and_independent_approval(icms):
    root, group, institution, section, offering = setup_assessment_offering(icms)
    student = insert_placed_student(icms, group, institution, section["id"], OWNER, "GRAD-101")
    other_student = insert_placed_student(icms, group, institution, section["id"], OWNER, "GRAD-102")
    foreign_root, foreign_group = icms.group("Foreign education group", "foreign-registrar")
    base = f"{root}/students/{student}"
    url = f"{base}/graduation"
    award_date = utcnow().date().isoformat()
    request = {"policy_version": 1, "award_date": award_date}

    with icms.client(OWNER) as owner:
        reviewers = [
            "approval.read",
            "approval.decide",
            "assessment.read",
            "progression.read",
            "graduation.read",
        ]
        icms.member(owner, root, "graduation-reviewer", reviewers, "institution", institution)
        icms.member(
            owner, root, "graduation-verifier", reviewers + ["assessment.verify"], "institution", institution
        )
        icms.member(
            owner,
            root,
            "unqualified-graduation-reviewer",
            ["approval.read", "approval.decide"],
            "institution",
            institution,
        )
        other = checked(owner.post(f"{root}/directory/institution", json={"name": "Second college"}), 201)
        icms.member(
            owner,
            root,
            "outside-graduation",
            ["graduation.read", "graduation.award"],
            "institution",
            other["id"],
        )
        checked(owner.post(f"{root}/approvals/templates", json=TEMPLATE), 201)
        for key in ("graduation", "academic-rollover", "student-standing"):
            template(owner, root, key)
        checked(
            owner.post(
                f"{root}/approvals",
                json={
                    "template_key": "graduation",
                    "institution_id": institution,
                    "title": "Use the student's graduation screen",
                },
            ),
            422,
        )
        assert checked(owner.get(url))["policy"] is None
        [curriculum] = checked(owner.get(f"{url}/curricula"))
        policy = {
            "curriculum_id": curriculum["id"],
            "credential": "Computing diploma",
            "minimum_credits": "3.25",
            "version": 0,
        }
        checked(owner.put(f"{url}/policy", json=policy | {"minimum_credits": "4.00"}), 422)
        checked(owner.put(f"{url}/policy", json=policy))
        checked(owner.put(f"{url}/policy", json=policy), 409)
        checked(owner.post(f"{url}/requests", json=request | {"award_date": "2999-01-01"}), 422)
        eligibility = checked(owner.get(url))["eligibility"]
        assert eligibility["missing_required_codes"] == ["DB300"] and not eligibility["eligible"]
        checked(owner.post(f"{url}/requests", json=request), 409)

        for student_id in (student, other_student):
            registration(owner, root, offering, student_id)
        with icms.client("graduation-verifier") as verifier, icms.client("graduation-reviewer") as reviewer:
            assessment = publish_assessment(
                owner,
                verifier,
                reviewer,
                root,
                offering,
                "Official course component",
                "100",
                {student: "85", other_student: "50"},
            )
            checked(owner.post(f"{url}/requests", json=request), 409)
            prepare_results(owner, reviewer, root, offering, assessment)
            assert checked(owner.get(url))["eligibility"]["eligible"]
            check_failure = f"{root}/students/{other_student}/graduation"
            checked(owner.post(f"{check_failure}/requests", json=request), 409)

            term = checked(owner.get(f"{root}/directory/semester"))["items"][0]
            next_section = create_section(
                owner, root, term["parent_id"], "Next term", "2027-01-04", "2027-06-24"
            )
            progression = f"{root}/progression/sections/{section['id']}"
            checked(
                owner.put(
                    f"{progression}/policy",
                    json={
                        "version": 0,
                        "minimum_credits": "3.25",
                        "credit_window": "cumulative",
                        "maximum_backlogs": 0,
                    },
                )
            )
            plan = {"target_section_id": next_section["id"]}
            preview = checked(owner.post(f"{progression}/preview", json=plan))
            rollover = checked(
                owner.post(
                    f"{progression}/rollovers", json=plan | {"preview_token": preview["preview_token"]}
                ),
                201,
            )
            checked(reviewer.post(f"{root}/approvals/{rollover['id']}/decisions", json=APPROVE), 204)

            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(pool.map(lambda _: owner.post(f"{url}/requests", json=request), range(2)))
            assert sorted(response.status_code for response in responses) == [201, 409]
            application = next(response.json() for response in responses if response.status_code == 201)
            approval = f"{root}/approvals/{application['id']}"
            record = f"{url}/requests/{application['id']}/award"
            checked(owner.post(f"{approval}/decisions", json=APPROVE), 403)
            checked(owner.post(record, json={"version": 1}), 409)
            with icms.client("unqualified-graduation-reviewer") as blind:
                assert checked(blind.get(approval))["graduation_review"] is None
                checked(blind.post(f"{approval}/decisions", json=APPROVE), 403)
            assert checked(reviewer.get(approval))["graduation_review"]["credential"] == "Computing diploma"
            checked(reviewer.post(f"{approval}/decisions", json=APPROVE), 204)

        standing = checked(
            owner.post(
                f"{base}/standing/requests",
                json={
                    "action": "suspend",
                    "current_version": 0,
                    "reason": "Registrar must settle this review",
                },
            ),
            201,
        )
        checked(owner.post(record, json={"version": 2}), 409)
        checked(
            owner.post(f"{root}/approvals/{standing['id']}/decisions", json=APPROVE | {"action": "cancel"}),
            204,
        )
        checked(
            owner.put(f"{url}/policy", json=policy | {"version": 1, "credential": "Revised program diploma"})
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: checked(owner.post(record, json={"version": 2})), range(2)))
        assert results[0] == results[1] and results[0]["status"] == "awarded"
        assert results[0]["credential"] == "Computing diploma" and results[0]["policy_version"] == 1
        assert results[0]["courses"][0]["code"] == "DB300" and results[0]["earned_credits"] == "3.25"
        assert checked(owner.get(f"{base}/standing"))["current_status"] == "graduated"
        assert (
            checked(owner.get(f"{root}/students", params={"standing": "graduated"}))["items"][0]["id"]
            == student
        )
        checked(owner.post(f"{root}/progression/rollovers/{rollover['id']}/apply", json={"version": 2}), 409)
        registration(owner, root, offering, student, active=False)
        checked(
            owner.put(
                f"{root}/teaching/offerings/{offering}/registrations/{student}", json={"registered": True}
            ),
            409,
        )
        assert checked(owner.get(f"{base}/academic-history"))["items"][0]["outcome"] == "passed"
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

        with icms.client("outside-graduation") as outsider:
            checked(outsider.get(url), 404)
            checked(outsider.post(record, json={"version": 2}), 404)
        with icms.client("foreign-registrar") as foreign:
            checked(foreign.get(url), 404)
            checked(foreign.get(f"{foreign_root}/students/{student}/graduation"), 404)

    with Session(icms.app.state.engine) as session:
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.execute(
                update(Graduation).where(Graduation.id == application["id"]).values(credential="Edited")
            )
        session.rollback()
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, foreign_group)
            assert session.get(Graduation, application["id"]) is None
            assert session.scalars(select(GraduationPolicy)).all() == []

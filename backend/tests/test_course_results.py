from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.assessments.course_models import CourseResult, CourseResultBatch
from backend.app.core.database import set_tenant, uid
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, SETUP, TEMPLATE, registration, setup_assessment_offering
from backend.tests.test_teaching import insert_placed_student

APPROVE = {"action": "approve", "version": 1, "reason": "Verified the submitted outcomes"}


def publish_assessment(
    owner, verifier, approver, root, offering_id, name, maximum, scores, *, assessment_date=None
):
    setup = SETUP | {"title": name, "max_points": maximum}
    if assessment_date:
        setup["assessment_date"] = assessment_date
    record = checked(
        owner.post(f"{root}/assessments/offerings/{offering_id}", json=setup),
        201,
    )
    url = f"{root}/assessments/{record['id']}"
    saved = checked(
        owner.patch(
            f"{url}/marks",
            json={
                "version": 1,
                "marks": [
                    {
                        "student_id": student,
                        "status": "absent" if score is None else "scored",
                        "points": score,
                    }
                    for student, score in scores.items()
                ],
            },
        )
    )
    submission = checked(owner.post(f"{url}/submit", json={"version": saved["version"]}))
    approval = f"{root}/approvals/{submission['review']['id']}/decisions"
    checked(verifier.post(approval, json=APPROVE), 204)
    checked(approver.post(approval, json=APPROVE | {"version": 2}), 204)
    approved = checked(owner.get(url))
    return checked(owner.post(f"{url}/publish", json={"version": approved["version"]}))["id"]


def test_weighted_course_results_require_current_preview_and_award_credits_on_publication(icms):
    root, group, institution, section, offering = setup_assessment_offering(icms)
    base = f"{root}/course-results/offerings/{offering}"
    a, b, c = [
        insert_placed_student(icms, group, institution, section["id"], OWNER, f"COURSE-10{i}")
        for i in range(3)
    ]
    with icms.client(OWNER) as owner:
        reviewer_permissions = ["approval.read", "approval.decide", "assessment.read"]
        icms.member(
            owner,
            root,
            "course-verifier",
            reviewer_permissions + ["assessment.verify"],
            "institution",
            institution,
        )
        icms.member(owner, root, "course-approver", reviewer_permissions, "institution", institution)
        icms.member(
            owner, root, "approval-only", ["approval.read", "approval.decide"], "institution", institution
        )
        icms.member(owner, root, "published-reader", ["assessment.results"], "institution", institution)
        checked(owner.post(f"{root}/approvals/templates", json=TEMPLATE), 201)
        checked(
            owner.post(
                f"{root}/approvals/templates",
                json={
                    "key": "course-completion",
                    "name": "Course completion",
                    "expected_version": 0,
                    "stages": [{"label": "Course result approval"}],
                },
            ),
            201,
        )
        for student in (a, b):
            registration(owner, root, offering, student)
        with icms.client("course-verifier") as verifier, icms.client("course-approver") as approver:
            first = publish_assessment(
                owner, verifier, approver, root, offering, "Component 1", "60", {a: "30", b: "36"}
            )
            second = publish_assessment(
                owner, verifier, approver, root, offering, "Component 2", "100", {a: "80", b: None}
            )
        assert {item["id"] for item in checked(owner.get(f"{base}/components"))["items"]} == {first, second}
        plan = {
            "pass_percent": "65",
            "components": [
                {"assessment_id": first, "weight": "40"},
                {"assessment_id": second, "weight": "60"},
            ],
        }
        checked(owner.post(f"{base}/preview", json=plan | {"components": plan["components"][:1]}), 422)
        checked(
            owner.post(
                f"{base}/preview", json=plan | {"components": [{"assessment_id": uid(), "weight": "100"}]}
            ),
            422,
        )
        preview = checked(owner.post(f"{base}/preview", json=plan))
        first_row, second_row = preview["items"]
        assert (first_row["id"], first_row["percentage"], first_row["outcome"], first_row["credits"]) == (
            a,
            "68.00",
            "passed",
            "3.25",
        )
        assert (second_row["id"], second_row["percentage"], second_row["outcome"]) == (b, None, "incomplete")
        zero = checked(owner.post(f"{base}/preview", json=plan | {"absence_as_zero": True}))
        assert (zero["items"][1]["percentage"], zero["items"][1]["outcome"]) == ("24.00", "failed")

        registration(owner, root, offering, c)
        checked(owner.post(f"{base}/submit", json=plan | {"preview_token": preview["preview_token"]}), 409)
        current = checked(owner.post(f"{base}/preview", json=plan))
        request = plan | {"preview_token": current["preview_token"]}
        batch = checked(owner.post(f"{base}/submit", json=request), 201)
        url = f"{root}/course-results/{batch['id']}"
        approval = f"{root}/approvals/{batch['id']}"
        assert batch["status"] == "pending"
        checked(owner.post(f"{base}/submit", json=request), 409)
        checked(owner.post(f"{url}/publish", json={"version": 1}), 409)
        checked(owner.post(f"{approval}/decisions", json=APPROVE), 403)
        with icms.client("published-reader") as reader:
            checked(reader.get(url), 404)
            assert checked(reader.get(base))["items"] == []
        with icms.client("approval-only") as outsider:
            assert checked(outsider.get(approval))["course_review"] is None
            checked(outsider.post(f"{approval}/decisions", json=APPROVE), 403)
        with icms.client("course-approver") as approver:
            assert checked(approver.get(approval))["course_review"]["roster_count"] == 3
            checked(approver.post(f"{approval}/decisions", json=APPROVE), 204)

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(
                workers.map(lambda _: checked(owner.post(f"{url}/publish", json={"version": 2})), range(2))
            )
        assert results[0] == results[1] and results[0]["status"] == "published"
        with icms.client("published-reader") as reader:
            report = checked(reader.get(url))
            assert report["summary"] == {"students": 3, "passed": 1, "failed": 0, "incomplete": 2}
            assert report["items"] == current["items"]
            assert report["component_titles"] == {first: "Component 1", second: "Component 2"}
            assert checked(reader.get(base))["items"] == results[:1]
        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.execute(
                    update(CourseResult).where(CourseResult.batch_id == batch["id"]).values(credits=0)
                )
            session.rollback()
            if session.get_bind().dialect.name == "postgresql":
                set_tenant(session, uid())
                assert (
                    session.scalar(select(CourseResultBatch).where(CourseResultBatch.id == batch["id"]))
                    is None
                )
                assert (
                    session.scalar(select(CourseResult).where(CourseResult.batch_id == batch["id"])) is None
                )
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

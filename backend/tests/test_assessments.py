from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.assessments.models import Assessment, AssessmentMark
from backend.app.core.database import set_tenant
from backend.tests.conftest import checked
from backend.tests.test_teaching import insert_placed_student, teaching_fixture

OWNER = "assessment-owner"
SETUP = {
    "title": "Internal assessment 1",
    "assessment_date": "2026-11-10",
    "max_points": "1000",
    "grade_bands": [
        {"label": "Needs improvement", "minimum_percent": "0", "passing": False},
        {"label": "Pass", "minimum_percent": "60", "passing": True},
        {"label": "Full credit", "minimum_percent": "100", "passing": True},
    ],
}
TEMPLATE = {
    "key": "assessment-results",
    "name": "Internal assessment results",
    "expected_version": 0,
    "stages": [{"label": "Marks verification"}, {"label": "Result approval"}],
}


def setup_assessment_offering(icms):
    root, group, institution, structure, section, course = teaching_fixture(icms, "Academics", OWNER)
    with icms.client(OWNER) as owner:
        curriculum = checked(
            owner.post(
                f"{root}/teaching/curricula",
                json={
                    "regulation_id": structure["regulation"]["id"],
                    "title": "Assessment curriculum",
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
    return root, group, institution["id"], section, offering["id"]


@pytest.fixture
def assessment_setup(icms):
    return setup_assessment_offering(icms)


def registration(client, root, offering_id, student_id, active=True):
    checked(
        client.put(
            f"{root}/teaching/offerings/{offering_id}/registrations/{student_id}", json={"registered": active}
        )
    )


def test_assessment_revision_verification_publication_and_immutability(icms, assessment_setup):
    root, group, institution, section, offering = assessment_setup
    listing = f"{root}/assessments/offerings/{offering}"
    a, b, c = [
        insert_placed_student(icms, group, institution, section["id"], OWNER, f"REG-10{i}") for i in range(3)
    ]
    reviewers = ["approval.read", "approval.decide", "assessment.read"]
    decision = {"action": "approve", "reason": "Checked assessment records", "version": 1}
    with icms.client(OWNER) as owner:
        icms.member(
            owner,
            root,
            "mark-author",
            reviewers + ["assessment.mark", "assessment.verify"],
            "institution",
            institution,
        )
        icms.member(
            owner, root, "marks-reviewer", reviewers + ["assessment.verify"], "institution", institution
        )
        _, final_role, _ = icms.member(owner, root, "result-approver", reviewers, "institution", institution)
        icms.member(owner, root, "result-reader", ["assessment.results"], "institution", institution)
        checked(
            owner.post(f"{root}/approvals/templates", json=TEMPLATE | {"stages": TEMPLATE["stages"][:1]}), 422
        )
        checked(
            owner.post(
                f"{root}/approvals/templates",
                json=TEMPLATE
                | {
                    "stages": [
                        {"label": "Verifier", "role_id": final_role["id"]},
                        {"label": "Approver"},
                    ]
                },
            ),
            422,
        )
        checked(owner.post(f"{root}/approvals/templates", json=TEMPLATE), 201)
        checked(
            owner.post(
                f"{root}/approvals",
                json={
                    "template_key": TEMPLATE["key"],
                    "title": "Unlinked",
                    "institution_id": institution,
                },
            ),
            422,
        )
        assessment = checked(owner.post(listing, json=SETUP), 201)
        url = f"{root}/assessments/{assessment['id']}"
        marks_url = f"{url}/marks"
        assert assessment["max_points"] == "1000.00"
        registration(owner, root, offering, a)
        registration(owner, root, offering, b)
        checked(owner.post(f"{url}/submit", json={"version": 1}), 409)

        with icms.client("result-reader") as reader:
            assert checked(reader.get(listing))["items"] == []
            checked(reader.get(url), 404)
            checked(reader.get(marks_url), 404)
        with icms.client("mark-author") as marker:
            partial = {"version": 1, "marks": [{"student_id": a, "status": "scored", "points": "999.99"}]}
            assert checked(marker.patch(marks_url, json=partial))["roster_frozen"]
            checked(marker.patch(marks_url, json=partial), 409)
            checked(owner.post(f"{url}/submit", json={"version": 2}), 409)
            registration(owner, root, offering, b, active=False)
            registration(owner, root, offering, c)
            checked(
                marker.patch(
                    marks_url, json={"version": 2, "marks": [{"student_id": c, "status": "absent"}]}
                ),
                409,
            )
            checked(
                marker.patch(marks_url, json={"version": 2, "marks": [{"student_id": b, "status": "absent"}]})
            )

        report = checked(owner.get(marks_url))
        assert [row["id"] for row in report["items"]] == [a, b]
        assert report["items"][0]["percentage"] == "100.00" and report["items"][0]["grade"] == "Pass"
        assert report["items"][1]["grade"] is None
        assert report["summary"] == {"students": 2, "unmarked": 0, "absent": 1, "passed": 1, "failed": 0}
        first = checked(owner.post(f"{url}/submit", json={"version": 3}))
        first_approval = f"{root}/approvals/{first['review']['id']}"
        assert first["status"] == "in_review"
        checked(
            owner.patch(marks_url, json={"version": 4, "marks": [{"student_id": a, "status": "absent"}]}), 409
        )
        checked(owner.post(f"{url}/publish", json={"version": 4}), 409)
        with icms.client("mark-author") as marker:
            assert checked(marker.get(first_approval))["actions"] == []
            checked(marker.post(f"{first_approval}/decisions", json=decision), 403)
        checked(owner.post(f"{first_approval}/decisions", json=decision), 403)
        with icms.client("result-approver") as approver:
            checked(approver.post(f"{first_approval}/decisions", json=decision), 403)
        with icms.client("marks-reviewer") as verifier:
            checked(verifier.post(f"{first_approval}/decisions", json=decision | {"action": "return"}), 204)
        assert checked(owner.get(url))["status"] == "draft"
        assert checked(owner.get(first_approval))["status"] == "returned"

        with ThreadPoolExecutor(max_workers=2) as pool:
            submissions = list(pool.map(lambda _: owner.post(f"{url}/submit", json={"version": 5}), range(2)))
        assert sorted(response.status_code for response in submissions) == [200, 409]
        second = next(response.json() for response in submissions if response.status_code == 200)
        approval = f"{root}/approvals/{second['review']['id']}"
        assert approval != first_approval
        with icms.client("marks-reviewer") as verifier:
            assert checked(verifier.get(approval))["assessment_review"]["assessment_id"] == assessment["id"]
            checked(verifier.post(f"{approval}/decisions", json=decision), 204)
            checked(verifier.post(f"{approval}/decisions", json=decision | {"version": 2}), 403)
        assert checked(owner.get(url))["status"] == "in_review"
        with icms.client("result-approver") as approver:
            checked(approver.post(f"{approval}/decisions", json=decision | {"version": 2}), 204)
            checked(approver.post(f"{url}/publish", json={"version": 7}), 403)
        assert checked(owner.get(url))["status"] == "approved"
        with ThreadPoolExecutor(max_workers=2) as pool:
            published = list(
                pool.map(lambda _: checked(owner.post(f"{url}/publish", json={"version": 7})), range(2))
            )
        assert published[0] == published[1] and published[0]["status"] == "published"
        assert published[0]["published_at"]
        checked(owner.patch(url, json=SETUP | {"version": 8}), 409)
        with icms.client("result-reader") as reader:
            assert checked(reader.get(listing))["items"] == published[:1]
            assert checked(reader.get(url))["review"] is None
            assert checked(reader.get(marks_url))["items"] == report["items"]
            checked(
                reader.patch(
                    marks_url, json={"version": 8, "marks": [{"student_id": a, "status": "absent"}]}
                ),
                403,
            )

        with Session(icms.app.state.engine) as session:
            for statement in (
                update(Assessment)
                .where(Assessment.id == assessment["id"])
                .values(status="draft", published_at=None),
                update(AssessmentMark)
                .where(AssessmentMark.assessment_id == assessment["id"], AssessmentMark.student_id == a)
                .values(points=10),
                delete(AssessmentMark).where(AssessmentMark.assessment_id == assessment["id"]),
            ):
                set_tenant(session, group)
                with pytest.raises(IntegrityError):
                    session.execute(statement)
                session.rollback()
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]


def test_assessment_validation_and_scope(icms, assessment_setup):
    root, group, institution, section, offering = assessment_setup
    listing = f"{root}/assessments/offerings/{offering}"
    student = insert_placed_student(icms, group, institution, section["id"], OWNER, "REG-101")
    with icms.client(OWNER) as owner:
        for invalid in (
            {"assessment_date": "2026-12-31"},
            {"max_points": "0"},
            {"max_points": "100.001"},
            {"grade_bands": SETUP["grade_bands"][1:]},
            {
                "grade_bands": [
                    *SETUP["grade_bands"],
                    {"label": "PASS", "minimum_percent": "80", "passing": True},
                ]
            },
        ):
            checked(owner.post(listing, json=SETUP | invalid), 422)
        assessment = checked(owner.post(listing, json=SETUP), 201)
        url = f"{root}/assessments/{assessment['id']}"
        checked(owner.post(listing, json=SETUP), 409)
        checked(
            owner.patch(
                f"{root}/directory/semester/{section['parent_id']}",
                json={"version": 1, "ends_on": "2026-11-09"},
            ),
            409,
        )
        registration(owner, root, offering, student)
        mark = {"student_id": student, "status": "scored", "points": "1000.01"}
        checked(owner.patch(f"{url}/marks", json={"version": 1, "marks": [mark]}), 422)
        checked(owner.patch(f"{url}/marks", json={"version": 1, "marks": [mark | {"status": "absent"}]}), 422)
        checked(owner.patch(f"{url}/marks", json={"version": 1, "marks": [mark | {"points": "60.001"}]}), 422)
        checked(owner.patch(f"{url}/marks", json={"version": 1, "marks": [mark | {"points": "600.00"}]}))
        checked(owner.patch(url, json=SETUP | {"version": 2, "max_points": "599.00"}), 422)
        changed = checked(owner.patch(url, json=SETUP | {"version": 2, "title": "Edited assessment"}))
        assert changed["version"] == 3
        assert checked(owner.get(f"{url}/marks"))["items"][0]["grade"] == "Pass"
        other = checked(owner.post(f"{root}/directory/institution", json={"name": "Second college"}), 201)
        icms.member(
            owner,
            root,
            "out-of-scope-examiner",
            ["assessment.read", "assessment.mark"],
            "institution",
            other["id"],
        )
        with icms.client("out-of-scope-examiner") as outsider:
            checked(outsider.get(listing), 404)
            checked(outsider.get(f"{url}/marks"), 404)
            checked(
                outsider.patch(f"{url}/marks", json={"version": 3, "marks": [mark | {"points": "600"}]}), 404
            )

    other_root, other_group = icms.group("Second education group", "foreign-exam-owner")
    with icms.client("foreign-exam-owner") as foreign:
        checked(foreign.get(url), 404)
        checked(foreign.get(f"{other_root}/assessments/{assessment['id']}"), 404)
    with Session(icms.app.state.engine) as session:
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, other_group)
            assert session.scalar(select(Assessment).where(Assessment.id == assessment["id"])) is None
            assert (
                session.scalar(select(AssessmentMark).where(AssessmentMark.assessment_id == assessment["id"]))
                is None
            )

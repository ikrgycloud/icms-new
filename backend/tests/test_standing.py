from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, uid
from backend.app.standing.models import StandingChange
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, registration, setup_assessment_offering
from backend.tests.test_course_results import APPROVE
from backend.tests.test_progression import create_section, template
from backend.tests.test_teaching import insert_placed_student


def perform_change(owner, reviewer, root, base, action, version):
    req = checked(
        owner.post(
            f"{base}/requests",
            json={
                "action": action,
                "current_version": version,
                "reason": f"Reviewed evidence for {action}",
            },
        ),
        201,
    )
    checked(reviewer.post(f"{root}/approvals/{req['id']}/decisions", json=APPROVE), 204)
    return checked(owner.post(f"{base}/requests/{req['id']}/apply", json={"version": 2}))


def test_reviewed_student_standing_controls_registration_and_rollover(icms):
    root, group, institution, source, offering = setup_assessment_offering(icms)
    student = insert_placed_student(icms, group, institution, source["id"], OWNER, "STAND-100")
    base = f"{root}/students/{student}/standing"
    roster = f"{root}/teaching/offerings/{offering}"
    with icms.client(OWNER) as owner:
        template(owner, root, "student-standing")
        template(owner, root, "academic-rollover")
        icms.member(
            owner,
            root,
            "student-reviewer",
            [
                "student.standing.read",
                "progression.read",
                "approval.read",
                "approval.decide",
            ],
            "institution",
            institution,
        )
        icms.member(
            owner, root, "blind-reviewer", ["approval.read", "approval.decide"], "institution", institution
        )
        other = checked(owner.post(f"{root}/directory/institution", json={"name": "Second college"}), 201)
        icms.member(
            owner,
            root,
            "outside-registrar",
            ["student.standing.read", "student.standing.manage", "approval.submit"],
            "institution",
            other["id"],
        )
        assert checked(owner.get(base))["current_status"] == "active"
        suspend = {
            "action": "suspend",
            "current_version": 0,
            "reason": "Reviewed an academic conduct decision",
        }
        with icms.client("outside-registrar") as outside:
            checked(outside.get(base), 404)
            checked(outside.post(f"{base}/requests", json=suspend), 404)
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(lambda _: owner.post(f"{base}/requests", json=suspend), range(2)))
        assert sorted(response.status_code for response in responses) == [201, 409]
        first = next(response.json() for response in responses if response.status_code == 201)
        approval_url = f"{root}/approvals/{first['id']}"
        apply_url = f"{base}/requests/{first['id']}/apply"
        checked(owner.post(f"{apply_url}", json={"version": 1}), 409)
        checked(owner.post(f"{approval_url}/decisions", json=APPROVE), 403)
        with icms.client("blind-reviewer") as blind:
            assert checked(blind.get(approval_url))["standing_review"] is None
            checked(blind.post(f"{approval_url}/decisions", json=APPROVE), 403)
        with icms.client("student-reviewer") as reviewer:
            assert checked(reviewer.get(approval_url))["standing_review"]["target_status"] == "suspended"
            checked(reviewer.post(f"{approval_url}/decisions", json=APPROVE), 204)
            assert checked(owner.get(base))["current_status"] == "active"
            applied = checked(owner.post(apply_url, json={"version": 2}))
            assert applied["status"] == "applied" and applied == checked(
                owner.post(apply_url, json={"version": 2})
            )
            assert not checked(owner.get(f"{roster}/students"))
            checked(owner.put(f"{roster}/registrations/{student}", json={"registered": True}), 409)
            checked(owner.post(f"{base}/requests", json=suspend), 409)

            assert (
                perform_change(owner, reviewer, root, base, "discontinue", 1)["target_status"]
                == "discontinued"
            )
            assert perform_change(owner, reviewer, root, base, "readmit", 2)["target_status"] == "active"
            registration(owner, root, offering, student)

            term = checked(owner.get(f"{root}/directory/semester"))["items"][0]
            target = create_section(owner, root, term["parent_id"], "Second term", "2027-01-04", "2027-06-25")
            progression = f"{root}/progression/sections/{source['id']}"
            checked(
                owner.put(
                    f"{progression}/policy",
                    json={
                        "version": 0,
                        "minimum_credits": "0",
                        "credit_window": "term",
                        "maximum_backlogs": 0,
                        "allow_exceptions": True,
                    },
                )
            )
            plan = {
                "target_section_id": target["id"],
                "exceptions": [{"student_id": student, "reason": "Approved alternative assessment"}],
            }
            preview = checked(owner.post(f"{progression}/preview", json=plan))
            run = checked(
                owner.post(
                    f"{progression}/rollovers", json=plan | {"preview_token": preview["preview_token"]}
                ),
                201,
            )
            checked(reviewer.post(f"{root}/approvals/{run['id']}/decisions", json=APPROVE), 204)

            perform_change(owner, reviewer, root, base, "detain", 3)
            checked(owner.post(f"{progression}/preview", json=plan), 422)
            assert (
                "Academic standing is detained"
                in checked(owner.post(f"{progression}/preview", json={"target_section_id": target["id"]}))[
                    "items"
                ][0]["reasons"]
            )
            checked(owner.post(f"{root}/progression/rollovers/{run['id']}/apply", json={"version": 2}), 409)
            assert perform_change(owner, reviewer, root, base, "reinstate", 4)["target_status"] == "active"
            assert (
                perform_change(owner, reviewer, root, base, "record_absconded", 5)["target_status"]
                == "absconded"
            )
            assert perform_change(owner, reviewer, root, base, "readmit", 6)["target_status"] == "active"
            assert perform_change(owner, reviewer, root, base, "expire", 7)["target_status"] == "expired"

        result = checked(owner.get(base))
        assert result["current_version"] == 8 and result["current_status"] == "expired"
        assert len(result["items"]) == 8
        assert checked(owner.get(f"{root}/students"))["items"][0]["academic_standing"] == "expired"
        assert len(checked(owner.get(f"{root}/students", params={"standing": "expired"}))["items"]) == 1
        assert not checked(owner.get(f"{root}/students", params={"standing": "suspended"}))["items"]
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]
        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.execute(delete(StandingChange).where(StandingChange.id == first["id"]))
            session.rollback()
            if session.get_bind().dialect.name == "postgresql":
                set_tenant(session, uid())
                assert (
                    session.scalar(select(StandingChange.id).where(StandingChange.id == first["id"])) is None
                )

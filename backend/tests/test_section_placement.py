from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, uid
from backend.app.placements.models import SectionChange
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, registration, setup_assessment_offering
from backend.tests.test_course_results import APPROVE
from backend.tests.test_progression import create_section, template
from backend.tests.test_teaching import insert_placed_student


def placement_request(current, target):
    return {
        "source_section_id": current["current_section"]["id"] if current["current_section"] else None,
        "source_movement_id": current["current_movement_id"],
        "target_section_id": target,
        "reason": "Registrar reviewed the placement evidence",
    }


def test_reviewed_individual_assignment_transfer_and_rollover(icms):
    root, group, institution, source, offering = setup_assessment_offering(icms)
    foreign_root, foreign_group = icms.group("External placement group", "foreign-placement-owner")
    student = insert_placed_student(icms, group, institution, None, OWNER, "PLACE-101")
    base = f"{root}/students/{student}"
    url = f"{base}/placement"
    with icms.client(OWNER) as owner:
        same_term = checked(
            owner.post(
                f"{root}/directory/section", json={"parent_id": source["parent_id"], "name": "Section B"}
            ),
            201,
        )
        term = checked(owner.get(f"{root}/directory/semester"))["items"][0]
        next_term = create_section(owner, root, term["parent_id"], "Second term", "2027-01-04", "2027-06-24")
        other = checked(owner.post(f"{root}/directory/institution", json={"name": "Other college"}), 201)
        review_permissions = [
            "approval.read",
            "approval.decide",
            "student.placement.read",
            "progression.read",
        ]
        icms.member(owner, root, "placement-reviewer", review_permissions, "institution", institution)
        icms.member(
            owner,
            root,
            "blind-placement-reviewer",
            ["approval.read", "approval.decide"],
            "institution",
            institution,
        )
        icms.member(
            owner,
            root,
            "outside-placement",
            ["student.placement.read", "student.placement.manage"],
            "institution",
            other["id"],
        )
        template(owner, root, "section-placement")
        template(owner, root, "academic-rollover")

        original = checked(owner.get(url))
        assert original["current_section"] is None and original["can_request"]
        assignment = placement_request(original, source["id"])
        assert source["id"] in {row["id"] for row in checked(owner.get(f"{url}/destinations"))}
        with ThreadPoolExecutor(max_workers=2) as pool:
            submitted = list(pool.map(lambda _: owner.post(f"{url}/requests", json=assignment), range(2)))
        assert sorted(response.status_code for response in submitted) == [201, 409]
        first = next(response.json() for response in submitted if response.status_code == 201)
        approval = f"{root}/approvals/{first['id']}"
        first_apply = f"{url}/requests/{first['id']}/apply"
        checked(owner.post(f"{approval}/decisions", json=APPROVE), 403)
        checked(owner.post(first_apply, json={"version": 1}), 409)
        with icms.client("blind-placement-reviewer") as blind:
            assert checked(blind.get(approval))["placement_review"] is None
            checked(blind.post(f"{approval}/decisions", json=APPROVE), 403)

        with icms.client("placement-reviewer") as reviewer:
            assert checked(reviewer.get(approval))["placement_review"]["source_name"] is None
            checked(reviewer.post(f"{approval}/decisions", json=APPROVE), 204)
            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(
                    pool.map(lambda _: checked(owner.post(first_apply, json={"version": 2})), range(2))
                )
            assert outcomes[0] == outcomes[1] and outcomes[0]["status"] == "applied"
            after = checked(owner.get(url))
            assert after["current_movement_id"] == first["id"]
            assert checked(owner.get(f"{root}/students"))["items"][0]["initial_section_id"] is None
            checked(owner.post(f"{url}/requests", json=placement_request(after, next_term["id"])), 422)
            checked(
                owner.post(
                    f"{url}/requests",
                    json=placement_request(after, same_term["id"]) | {"source_movement_id": uid()},
                ),
                409,
            )
            assert [item["id"] for item in checked(owner.get(f"{url}/destinations"))] == [same_term["id"]]

            transfer = placement_request(after, same_term["id"])
            registration(owner, root, offering, student)
            checked(owner.post(f"{url}/requests", json=transfer), 409)
            registration(owner, root, offering, student, active=False)
            capacity = f"{root}/progression/sections/{same_term['id']}/capacity"
            checked(owner.put(capacity, json={"version": 0, "capacity": 1}))
            trial = checked(owner.post(f"{url}/requests", json=transfer), 201)
            checked(reviewer.post(f"{root}/approvals/{trial['id']}/decisions", json=APPROVE), 204)
            insert_placed_student(icms, group, institution, same_term["id"], OWNER, "PLACE-102")
            trial_path = f"{url}/requests/{trial['id']}"
            checked(owner.post(f"{trial_path}/apply", json={"version": 2}), 409)
            assert (
                checked(
                    owner.post(f"{trial_path}/close", json={"version": 2, "reason": "Section has no seats"})
                )["status"]
                == "closed"
            )
            checked(owner.put(capacity, json={"version": 1, "capacity": 2}))
            fresh = checked(owner.post(f"{url}/requests", json=transfer), 201)
            checked(reviewer.post(f"{root}/approvals/{fresh['id']}/decisions", json=APPROVE), 204)
            checked(owner.post(f"{url}/requests/{fresh['id']}/apply", json={"version": 2}))
            assert checked(owner.get(url))["current_section"]["id"] == same_term["id"]

            breakdown = checked(owner.get(f"{base}/academic-history"))
            assert breakdown["first_placement"] is None and breakdown["items"][0]["outcome"] == "withdrawn"
            movements = checked(owner.get(f"{base}/academic-history/placements"))["items"]
            assert [row["section_change_id"] for row in movements] == [fresh["id"], first["id"]]
            assert movements[1]["source_name"] == "Unassigned"

            rollover = f"{root}/progression/sections/{same_term['id']}"
            checked(
                owner.put(
                    f"{rollover}/policy",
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
                "target_section_id": next_term["id"],
                "exceptions": [{"student_id": student, "reason": "Reviewed placement policy"}],
            }
            preview = checked(owner.post(f"{rollover}/preview", json=plan))
            run = checked(
                owner.post(f"{rollover}/rollovers", json=plan | {"preview_token": preview["preview_token"]}),
                201,
            )
            checked(reviewer.post(f"{root}/approvals/{run['id']}/decisions", json=APPROVE), 204)
            checked(owner.post(f"{root}/progression/rollovers/{run['id']}/apply", json={"version": 2}))
            assert checked(owner.get(url))["current_movement_id"] == run["id"]

        with icms.client("outside-placement") as outsider:
            checked(outsider.get(url), 404)
            checked(outsider.post(f"{url}/requests", json=assignment), 404)
        with icms.client("foreign-placement-owner") as outsider:
            checked(outsider.get(url), 404)
            checked(outsider.get(f"{foreign_root}/students/{student}/placement"), 404)
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

    with Session(icms.app.state.engine) as session:
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.execute(delete(SectionChange).where(SectionChange.id == first["id"]))
        session.rollback()
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, foreign_group)
            assert session.get(SectionChange, first["id"]) is None

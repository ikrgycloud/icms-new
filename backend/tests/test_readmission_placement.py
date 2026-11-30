from concurrent.futures import ThreadPoolExecutor

from backend.app.core.database import uid
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, setup_assessment_offering
from backend.tests.test_course_results import APPROVE
from backend.tests.test_progression import create_section, template
from backend.tests.test_section_placement import placement_request
from backend.tests.test_standing import perform_change
from backend.tests.test_teaching import insert_placed_student


def test_readmission_placement_requires_current_link_and_uses_it_once(icms):
    root, group, institution, source, _ = setup_assessment_offering(icms)
    student = insert_placed_student(icms, group, institution, source["id"], OWNER, "READMIT-101")
    base = f"{root}/students/{student}"
    url = f"{base}/placement"
    standing = f"{base}/standing"
    with icms.client(OWNER) as owner:
        for key in ("student-standing", "section-placement"):
            template(owner, root, key)
        icms.member(
            owner,
            root,
            "readmission-reviewer",
            [
                "approval.read",
                "approval.decide",
                "student.standing.read",
                "student.placement.read",
            ],
            "institution",
            institution,
        )
        semester = checked(owner.get(f"{root}/directory/semester"))["items"][0]
        later = create_section(
            owner, root, semester["parent_id"], "Readmission term", "2027-01-04", "2027-03-30"
        )
        following = create_section(
            owner, root, semester["parent_id"], "Following term", "2027-04-01", "2027-06-24"
        )
        same = checked(
            owner.post(f"{root}/directory/section", json={"parent_id": semester["id"], "name": "Section C"}),
            201,
        )
        current = checked(owner.get(url))
        proposed = placement_request(current, later["id"])
        assert current["available_readmission_id"] is None
        checked(owner.post(f"{url}/requests", json=proposed), 422)
        checked(owner.post(f"{url}/requests", json=proposed | {"readmission_id": uid()}), 409)

        with icms.client("readmission-reviewer") as reviewer:
            perform_change(owner, reviewer, root, standing, "discontinue", 0)
            assert not checked(owner.get(url))["can_request"]
            first = perform_change(owner, reviewer, root, standing, "readmit", 1)["id"]
            assert checked(owner.get(url))["available_readmission_id"] == first
            assert [choice["id"] for choice in checked(owner.get(f"{url}/destinations"))] == [same["id"]]
            choices = checked(owner.get(f"{url}/destinations", params={"readmission_id": first}))
            assert {row["id"] for row in choices} == {later["id"], following["id"]}
            checked(
                owner.post(
                    f"{url}/requests",
                    json=proposed
                    | {
                        "readmission_id": first,
                        "target_section_id": same["id"],
                    },
                ),
                422,
            )
            request = checked(owner.post(f"{url}/requests", json=proposed | {"readmission_id": first}), 201)
            review = f"{root}/approvals/{request['id']}"
            assert checked(reviewer.get(review))["placement_review"]["readmission_id"] == first
            checked(reviewer.post(f"{review}/decisions", json=APPROVE), 204)

            perform_change(owner, reviewer, root, standing, "suspend", 2)
            perform_change(owner, reviewer, root, standing, "reinstate", 3)
            stale = f"{url}/requests/{request['id']}"
            checked(owner.post(f"{stale}/apply", json={"version": 2}), 409)
            checked(
                owner.post(f"{stale}/close", json={"version": 2, "reason": "Standing changed after review"})
            )
            perform_change(owner, reviewer, root, standing, "expire", 4)
            current_readmission = perform_change(owner, reviewer, root, standing, "readmit", 5)["id"]
            assert current_readmission != first

            checked(
                owner.put(
                    f"{root}/progression/sections/{later['id']}/capacity", json={"version": 0, "capacity": 1}
                )
            )
            request = checked(
                owner.post(f"{url}/requests", json=proposed | {"readmission_id": current_readmission}), 201
            )
            checked(reviewer.post(f"{root}/approvals/{request['id']}/decisions", json=APPROVE), 204)
            apply = f"{url}/requests/{request['id']}/apply"
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: checked(owner.post(apply, json={"version": 2})), range(2)))
            assert results[0] == results[1] and results[0]["readmission_id"] == current_readmission

        reentered = checked(owner.get(url))
        assert (
            reentered["current_section"]["id"] == later["id"]
            and reentered["available_readmission_id"] is None
        )
        checked(
            owner.post(
                f"{url}/requests",
                json=placement_request(reentered, following["id"])
                | {
                    "readmission_id": current_readmission,
                },
            ),
            409,
        )
        student_row = checked(owner.get(f"{root}/students"))["items"][0]
        assert student_row["id"] == student and student_row["initial_section_id"] == source["id"]
        assert (
            checked(owner.get(f"{base}/academic-history/placements"))["items"][0]["section_change_id"]
            == request["id"]
        )
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.academics.capacity import SectionCapacity
from backend.app.core.database import set_tenant
from backend.tests.conftest import checked
from backend.tests.test_course_results import APPROVE
from backend.tests.test_progression import template
from backend.tests.test_teaching import insert_placed_student, teaching_fixture


def accepted_application(owner, reviewer, root, institution, index):
    application = checked(
        owner.post(
            f"{root}/admissions",
            json={
                "institution_id": institution,
                "applicant_name": f"Seat applicant {index}",
                "email": f"seat-applicant-{index}@example.com",
                "intake": "2026–27",
            },
        ),
        201,
    )
    case = f"{root}/admissions/{application['id']}"
    checked(owner.post(f"{case}/transitions", json={"action": "submit", "version": 1}), 204)
    approval = checked(owner.get(case))["approval_id"]
    checked(reviewer.post(f"{root}/approvals/{approval}/decisions", json=APPROVE), 204)
    for action in ("offer", "accept"):
        version = checked(owner.get(case))["version"]
        checked(owner.post(f"{case}/transitions", json={"action": action, "version": version}), 204)
    return case, checked(owner.get(case))["version"]


def test_section_limits_serialize_the_last_enrollment_seat(icms):
    root, group, college, _, section, _ = teaching_fixture(icms, "Section capacity group", "capacity-owner")
    foreign, foreign_group = icms.group("Foreign group", "foreign-capacity-owner")
    section_id = section["id"]
    institution = college["id"]
    capacity_url = f"{root}/progression/sections/{section_id}/capacity"
    with icms.client("capacity-owner") as owner:
        template(owner, root, "admissions")
        icms.member(
            owner,
            root,
            "capacity-admissions-reviewer",
            ["approval.read", "approval.decide"],
            "institution",
            institution,
        )
        other = checked(owner.post(f"{root}/directory/institution", json={"name": "Other college"}), 201)
        icms.member(
            owner,
            root,
            "outside-capacity",
            ["progression.read", "progression.manage"],
            "institution",
            other["id"],
        )
        with icms.client("capacity-admissions-reviewer") as reviewer:
            cases = [accepted_application(owner, reviewer, root, institution, index) for index in (1, 2)]
        checked(owner.put(capacity_url, json={"version": 0, "capacity": 0}), 422)
        changed = checked(owner.put(capacity_url, json={"version": 0, "capacity": 1}))
        assert changed == {"capacity": 1, "allocated": 0, "available": 1, "version": 1}
        checked(owner.put(capacity_url, json={"version": 0, "capacity": 3}), 409)
        with icms.client("outside-capacity") as outsider:
            checked(outsider.get(capacity_url), 404)
            checked(outsider.put(capacity_url, json={"version": 1, "capacity": 2}), 404)
        with icms.client("foreign-capacity-owner") as outsider:
            checked(outsider.get(capacity_url), 404)
            checked(outsider.get(f"{foreign}/progression/sections/{section_id}/capacity"), 404)

        payloads = [
            {"registration_number": f"SEAT-{i + 1}", "version": version, "initial_section_id": section_id}
            for i, (_, version) in enumerate(cases)
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(
                pool.map(lambda i: owner.post(f"{cases[i][0]}/enrollment", json=payloads[i]), range(2))
            )
        assert sorted(response.status_code for response in responses) == [200, 409]
        winner = 0 if responses[0].status_code == 200 else 1
        loser = 1 - winner
        assert (
            checked(owner.post(f"{cases[winner][0]}/enrollment", json=payloads[winner]))
            == responses[winner].json()
        )
        assert checked(owner.get(cases[loser][0]))["status"] == "accepted"
        assert checked(owner.get(capacity_url))["allocated"] == 1
        choices = checked(
            owner.get(f"{root}/admissions/section-choices", params={"institution": institution})
        )
        assert section_id not in {item["id"] for item in choices}
        with pytest.raises(IntegrityError):
            insert_placed_student(icms, group, institution, section_id, "capacity-owner", "SEAT-99")

        checked(owner.put(capacity_url, json={"version": 1, "capacity": 2}))
        checked(owner.post(f"{cases[loser][0]}/enrollment", json=payloads[loser]))
        assert checked(owner.get(capacity_url))["available"] == 0
        checked(owner.put(capacity_url, json={"version": 2, "capacity": 1}), 409)
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

    with Session(icms.app.state.engine) as session:
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, foreign_group)
            assert session.get(SectionCapacity, section_id) is None

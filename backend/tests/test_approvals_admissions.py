from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.admissions.models import Student
from backend.app.core.database import set_tenant
from backend.tests.conftest import checked
from backend.tests.test_academics import academic_hierarchy

WRITER = [
    "directory.read",
    "admissions.read",
    "admissions.write",
    "approval.submit",
    "approval.read",
    "student.read",
]
CHECKER = ["approval.read", "approval.decide", "admissions.read"]


def test_admission_pipeline_and_role_specific_review(icms):
    root, group_id = icms.group("Education Group", "group-owner")
    with icms.client("group-owner") as manager:
        main = checked(manager.post(f"{root}/directory/institution", json={"name": "Main"}), 201)
        branch = checked(manager.post(f"{root}/directory/institution", json={"name": "Branch"}), 201)
        sections = []
        for institution in (main, branch):
            year = academic_hierarchy(manager, root, institution)["year"]
            term = checked(
                manager.post(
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
            sections.append(
                checked(
                    manager.post(
                        f"{root}/directory/section",
                        json={
                            "parent_id": term["id"],
                            "name": "Section A",
                        },
                    ),
                    201,
                )
            )
        icms.member(manager, root, "applicant-maker", WRITER + ["approval.decide"], "institution", main["id"])
        _, checker_role, _ = icms.member(manager, root, "checker-user", CHECKER, "institution", main["id"])
        icms.member(manager, root, "branch-review", CHECKER, "institution", branch["id"])

        with (
            icms.client("applicant-maker") as maker,
            icms.client("checker-user") as checker,
            icms.client("branch-review") as outsider,
        ):
            candidate = checked(
                maker.post(
                    f"{root}/admissions",
                    json={
                        "institution_id": main["id"],
                        "email": "candidate@example.com",
                        "intake": "2026–27",
                        "applicant_name": "Synthetic Applicant",
                    },
                ),
                201,
            )
            case = f"{root}/admissions/{candidate['id']}"
            checked(maker.post(f"{case}/transitions", json={"action": "submit", "version": 1}), 409)
            checked(maker.post(f"{case}/transitions", json={"action": "offer", "version": 1}), 409)
            checked(
                maker.post(
                    f"{root}/admissions",
                    json={
                        "institution_id": branch["id"],
                        "email": "candidate@example.com",
                        "intake": "2026–27",
                        "applicant_name": "Wrong Campus",
                    },
                ),
                404,
            )
            template = {
                "key": "admissions",
                "name": "Applications",
                "expected_version": 0,
                "stages": [
                    {"label": "Eligibility", "role_id": checker_role["id"]},
                    {"label": "Final review"},
                ],
            }
            checked(manager.post(f"{root}/approvals/templates", json=template), 201)
            checked(maker.post(f"{case}/transitions", json={"action": "submit", "version": 1}), 204)
            waiting = checked(maker.get(case))
            approval = f"{root}/approvals/{waiting['approval_id']}"
            checked(
                manager.post(
                    f"{root}/approvals/templates",
                    json=template
                    | {
                        "expected_version": 1,
                        "stages": [{"label": "Updated review"}],
                    },
                ),
                201,
            )
            assert checked(outsider.get(f"{root}/approvals"))["items"] == []
            checked(outsider.get(case), 404)
            checked(outsider.get(approval), 404)
            assert checked(maker.get(approval))["actions"] == ["cancel"]
            decision = {"action": "approve", "version": 1, "reason": "Eligibility verified"}
            checked(maker.post(f"{approval}/decisions", json=decision), 403)
            checked(manager.post(f"{approval}/decisions", json=decision), 403)

            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(
                    pool.map(lambda _: checker.post(f"{approval}/decisions", json=decision), range(2))
                )
            assert sorted(response.status_code for response in responses) == [204, 409]
            pending = checked(checker.get(approval))
            assert (pending["template"]["version"], pending["current_stage"], pending["status"]) == (
                1,
                "Final review",
                "pending",
            )
            assert pending["actions"] == []
            checked(checker.post(f"{approval}/decisions", json=decision | {"version": 2}), 403)
            checked(manager.post(f"{approval}/decisions", json=decision | {"version": 2}), 204)
            assert checked(maker.get(case))["status"] == "approved"
            for action in ("offer", "accept"):
                version = checked(maker.get(case))["version"]
                checked(maker.post(f"{case}/transitions", json={"action": action, "version": version}), 204)
            enrollment = {"registration_number": "std-2601", "version": checked(maker.get(case))["version"]}
            choices = checked(maker.get(f"{root}/admissions/section-choices?institution={main['id']}"))
            assert [choice["id"] for choice in choices] == [sections[0]["id"]]
            checked(
                maker.post(
                    f"{case}/enrollment",
                    json=enrollment
                    | {
                        "initial_section_id": sections[1]["id"],
                    },
                ),
                404,
            )
            enrollment["initial_section_id"] = sections[0]["id"]
            student = checked(maker.post(f"{case}/enrollment", json=enrollment))
            assert student["registration_number"] == "STD-2601"
            assert student["initial_section_name"] == "Section A"
            with Session(icms.app.state.engine) as db:
                set_tenant(db, group_id)
                try:
                    db.execute(
                        update(Student)
                        .where(Student.id == student["id"])
                        .values(initial_section_id=sections[1]["id"])
                    )
                except IntegrityError:
                    db.rollback()
                else:
                    raise AssertionError("The database allowed placement at another institution")
            assert checked(maker.post(f"{case}/enrollment", json=enrollment))["id"] == student["id"]
            assert checked(maker.get(f"{root}/students?q=std-2601"))["items"] == [student]
            checked(
                maker.post(f"{case}/enrollment", json=enrollment | {"registration_number": "different"}), 409
            )
            audit_log = manager.get(f"{root}/audit?limit=100").text
            assert "candidate@example.com" not in audit_log
            assert "Synthetic Applicant" not in audit_log
            assert checked(manager.post(f"{root}/audit/verify"))["valid"] is True

import csv
from concurrent.futures import ThreadPoolExecutor
from io import StringIO

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, uid
from backend.app.progression.models import CurrentPlacement, Rollover
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, TEMPLATE, registration, setup_assessment_offering
from backend.tests.test_course_results import APPROVE, publish_assessment
from backend.tests.test_teaching import insert_placed_student


def template(client, root, key):
    checked(
        client.post(
            f"{root}/approvals/templates",
            json={
                "key": key,
                "name": key.replace("-", " ").title(),
                "expected_version": 0,
                "stages": [{"label": "Independent review"}],
            },
        ),
        201,
    )


def create_section(client, root, year_id, title, start, end):
    term = checked(
        client.post(
            f"{root}/directory/semester",
            json={
                "parent_id": year_id,
                "name": title,
                "starts_on": start,
                "ends_on": end,
            },
        ),
        201,
    )
    return checked(
        client.post(f"{root}/directory/section", json={"parent_id": term["id"], "name": title + " section"}),
        201,
    )


def prepare_results(owner, reviewer, root, offering, assessment_id, *, publish_template=True):
    if publish_template:
        template(owner, root, "course-completion")
    base = f"{root}/course-results/offerings/{offering}"
    policy = {"pass_percent": "60", "components": [{"assessment_id": assessment_id, "weight": "100"}]}
    preview = checked(owner.post(f"{base}/preview", json=policy))
    batch = checked(
        owner.post(f"{base}/submit", json=policy | {"preview_token": preview["preview_token"]}), 201
    )
    checked(reviewer.post(f"{root}/approvals/{batch['id']}/decisions", json=APPROVE), 204)
    checked(owner.post(f"{root}/course-results/{batch['id']}/publish", json={"version": 2}))


def finalize_attendance(owner, root, offering, section, first, second):
    room = checked(
        owner.post(
            f"{root}/directory/room", json={"parent_id": section["campus_id"], "name": "Lecture room"}
        ),
        201,
    )
    session = checked(
        owner.post(
            f"{root}/timetable/sessions",
            json={
                "offering_id": offering,
                "room_id": room["id"],
                "session_date": "2026-11-10",
                "starts_at": "09:00",
                "ends_at": "10:00",
            },
        ),
        201,
    )
    checked(
        owner.put(
            f"{root}/timetable/sessions/{session['id']}/attendance",
            json={
                "version": 1,
                "finalize": True,
                "marks": [{"student_id": first, "mark": "present"}, {"student_id": second, "mark": "absent"}],
            },
        )
    )
    checked(
        owner.put(
            f"{root}/timetable/offerings/{offering}/attendance-policy",
            json={
                "version": 0,
                "minimum_percent": "75",
                "late_as_present": True,
                "excused_in_total": False,
            },
        )
    )


def test_approved_term_and_year_rollover_credit_attendance_history_and_reversal(icms):
    root, group, institution, source, offering = setup_assessment_offering(icms)
    base = f"{root}/progression/sections/{source['id']}"
    first, second, exception = [
        insert_placed_student(icms, group, institution, source["id"], OWNER, f"ROLL-10{i}") for i in range(3)
    ]
    academic_history = f"{root}/students/{first}/academic-history"
    with icms.client(OWNER) as owner:
        reviewer_permissions = ["approval.read", "approval.decide", "assessment.read", "progression.read"]
        icms.member(owner, root, "progression-reviewer", reviewer_permissions, "institution", institution)
        icms.member(
            owner,
            root,
            "progression-verifier",
            reviewer_permissions + ["assessment.verify"],
            "institution",
            institution,
        )
        icms.member(
            owner, root, "progression-blind", ["approval.read", "approval.decide"], "institution", institution
        )
        icms.member(
            owner,
            root,
            "progression-planner",
            ["progression.read", "progression.manage"],
            "institution",
            institution,
        )
        checked(owner.post(f"{root}/approvals/templates", json=TEMPLATE), 201)
        for student in (first, second):
            registration(owner, root, offering, student)
        before_publication = checked(owner.get(academic_history))
        assert before_publication["items"][0]["outcome"] == "awaiting_result"
        assert before_publication["items"][0]["percentage"] is None
        with icms.client("progression-verifier") as verifier, icms.client("progression-reviewer") as reviewer:
            assessment = publish_assessment(
                owner,
                verifier,
                reviewer,
                root,
                offering,
                "Official source result",
                "100",
                {first: "88", second: "51"},
            )
            prepare_results(owner, reviewer, root, offering, assessment)
        finalize_attendance(owner, root, offering, source, first, second)

        term = next(
            row
            for row in checked(owner.get(f"{root}/directory/semester"))["items"]
            if row["id"] == source["parent_id"]
        )
        year = next(
            row
            for row in checked(owner.get(f"{root}/directory/academic-year"))["items"]
            if row["id"] == term["parent_id"]
        )
        target = create_section(owner, root, year["id"], "Second term", "2027-01-04", "2027-06-30")
        following = checked(
            owner.post(
                f"{root}/directory/academic-year",
                json={
                    "parent_id": year["parent_id"],
                    "name": "2027–28",
                    "starts_on": "2027-07-01",
                    "ends_on": "2028-06-30",
                },
            ),
            201,
        )
        year_target = create_section(owner, root, following["id"], "First term", "2027-07-05", "2027-12-14")
        assert {item["id"] for item in checked(owner.get(f"{base}/destinations"))} == {
            target["id"],
            year_target["id"],
        }

        for key in ("academic-rollover", "rollover-reversal"):
            template(owner, root, key)
        policy = {
            "version": 0,
            "minimum_credits": "3.25",
            "credit_window": "cumulative",
            "maximum_backlogs": 0,
            "minimum_result_percent": "60",
            "require_attendance": True,
            "allow_exceptions": True,
        }
        assert checked(owner.put(f"{base}/policy", json=policy))["version"] == 1
        checked(owner.put(f"{base}/policy", json=policy), 409)
        plan = {
            "target_section_id": target["id"],
            "exceptions": [
                {"student_id": exception, "reason": "Approved cohort placement under the transition policy"}
            ],
        }
        checked(owner.post(f"{base}/preview", json=plan | {"target_section_id": source["id"]}), 422)
        with icms.client("progression-planner") as planner:
            checked(planner.post(f"{base}/preview", json=plan), 403)
        preview = checked(owner.post(f"{base}/preview", json=plan))
        assert preview["transition"] == "semester"
        a, b, c = preview["items"]
        assert (a["outcome"], a["credits"]) == ("eligible", "3.25")
        assert (b["outcome"], b["backlogs"]) == ("held", ["DB300"])
        assert "DB300 attendance below the minimum" in b["reasons"]
        assert "DB300 result below the minimum" in b["reasons"]
        assert c["outcome"] == "exception"
        held = insert_placed_student(icms, group, institution, source["id"], OWNER, "ROLL-103")
        checked(owner.post(f"{base}/rollovers", json=plan | {"preview_token": preview["preview_token"]}), 409)

        preview = checked(owner.post(f"{base}/preview", json=plan))
        capacity_url = f"{root}/progression/sections/{target['id']}/capacity"
        checked(owner.put(capacity_url, json={"capacity": 1, "version": 0}))
        preview = checked(owner.post(f"{base}/preview", json=plan))
        assert preview["destination_capacity"] == {"capacity": 1, "allocated": 0, "available": 1, "version": 1}
        checked(owner.post(f"{base}/rollovers", json=plan | {"preview_token": preview["preview_token"]}), 409)
        checked(owner.put(capacity_url, json={"capacity": 2, "version": 1}))
        run = checked(
            owner.post(f"{base}/rollovers", json=plan | {"preview_token": preview["preview_token"]}), 201
        )
        url = f"{root}/progression/rollovers/{run['id']}"
        approval = f"{root}/approvals/{run['id']}"
        assert run["summary"] == {"eligible": 1, "held": 2, "exception": 1}
        checked(owner.post(f"{url}/apply", json={"version": 1}), 409)
        checked(owner.post(f"{approval}/decisions", json=APPROVE), 403)
        with icms.client("progression-blind") as blind:
            assert checked(blind.get(approval))["rollover_review"] is None
            checked(blind.post(f"{approval}/decisions", json=APPROVE), 403)
        with icms.client("progression-reviewer") as reviewer:
            assert checked(reviewer.get(approval))["rollover_review"]["rollover_id"] == run["id"]
            checked(reviewer.post(f"{approval}/decisions", json=APPROVE), 204)
        checked(owner.put(capacity_url, json={"capacity": 1, "version": 2}))
        checked(owner.post(f"{url}/apply", json={"version": 2}), 409)
        checked(owner.put(capacity_url, json={"capacity": 2, "version": 3}))
        with ThreadPoolExecutor(max_workers=2) as pool:
            applications = list(
                pool.map(lambda _: checked(owner.post(f"{url}/apply", json={"version": 2})), range(2))
            )
        assert applications[0] == applications[1] and applications[0]["status"] == "applied"
        assert checked(owner.get(capacity_url))["available"] == 0
        checked(owner.put(capacity_url, json={"capacity": 1, "version": 4}), 409)
        student_rows = {student["id"]: student for student in checked(owner.get(f"{root}/students"))["items"]}
        assert all(student_rows[key]["initial_section_id"] == source["id"] for key in student_rows)
        assert all(student_rows[key]["current_section_id"] == target["id"] for key in (first, exception))
        assert all(student_rows[key]["current_section_id"] == source["id"] for key in (second, held))
        assert {row["placement"] for row in checked(owner.get(url))["items"]} == {"held", "at_destination"}
        active_roster = checked(owner.get(f"{root}/teaching/offerings/{offering}/registrations"))["items"]
        assert {row["id"] for row in active_roster} == {first, second}

        requested = checked(
            owner.post(f"{url}/reversals", json={"version": 2, "reason": "Restore the source cohort"}), 201
        )
        reversal = requested["reversal"]["id"]
        reverse_input = {"reversal_id": reversal, "version": 2}
        checked(owner.post(f"{url}/reverse", json=reverse_input), 409)
        with icms.client("progression-reviewer") as reviewer:
            checked(reviewer.post(f"{root}/approvals/{reversal}/decisions", json=APPROVE), 204)
        checked(owner.put(f"{base}/capacity", json={"capacity": 2, "version": 0}))
        checked(owner.post(f"{url}/reverse", json=reverse_input), 409)
        checked(owner.put(f"{base}/capacity", json={"capacity": None, "version": 1}))
        reversed_run = checked(owner.post(f"{url}/reverse", json=reverse_input))
        assert reversed_run["status"] == "reversed"
        assert checked(owner.post(f"{url}/reverse", json=reverse_input)) == reversed_run
        history = checked(owner.get(f"{root}/progression/students/{first}/history"))["items"]
        assert history[0]["rollover_id"] == run["id"] and history[0]["reversed_at"]

        year_plan = {"target_section_id": year_target["id"]}
        annual = checked(owner.post(f"{base}/preview", json=year_plan))
        assert annual["transition"] == "year"
        annual_run = checked(
            owner.post(f"{base}/rollovers", json=year_plan | {"preview_token": annual["preview_token"]}), 201
        )
        annual_path = f"{root}/progression/rollovers/{annual_run['id']}"
        with icms.client("progression-reviewer") as reviewer:
            checked(reviewer.post(f"{root}/approvals/{annual_run['id']}/decisions", json=APPROVE), 204)
        checked(owner.post(f"{annual_path}/apply", json={"version": 2}))
        previous = checked(owner.get(f"{root}/teaching/sections/{source['id']}/offerings"))["items"][0]
        later = checked(
            owner.post(
                f"{root}/teaching/offerings",
                json={
                    "section_id": year_target["id"],
                    "curriculum_id": previous["curriculum_id"],
                    "course_id": previous["course"]["course_id"],
                    "capacity": 3,
                },
            ),
            201,
        )
        registration(owner, root, later["id"], first)
        checked(owner.post(f"{annual_path}/reversals", json={"version": 2, "reason": "Analysis only"}), 409)
        checked(
            owner.put(
                f"{root}/teaching/offerings/{offering}/registrations/{first}", json={"registered": True}
            ),
            404,
        )
        registration(owner, root, offering, first, active=False)
        with icms.client("progression-verifier") as verifier, icms.client("progression-reviewer") as reviewer:
            retake = publish_assessment(
                owner,
                verifier,
                reviewer,
                root,
                later["id"],
                "Retake result",
                "100",
                {first: "92"},
                assessment_date="2027-11-10",
            )
            prepare_results(owner, reviewer, root, later["id"], retake, publish_template=False)

        official = checked(owner.get(academic_history))
        assert official["total_attempts"] == 2 and official["earned_credits"] == "3.25"
        assert official["current_placement"].endswith("First term · 2027–28")
        assert [item["percentage"] for item in official["items"]] == ["92.00", "88.00"]
        assert official["items"][1]["withdrawn_at"] and official["items"][1]["outcome"] == "passed"
        assert checked(owner.get(f"{academic_history}/years")) == [
            {"id": following["id"], "name": "2027–28"},
            {"id": year["id"], "name": year["name"]},
        ]
        without_match = checked(owner.get(academic_history, params={"q": "unavailable course"}))
        assert without_match["items"] == [] and without_match["total_attempts"] == 0
        assert checked(owner.get(academic_history, params={"offset": 25}))["total_attempts"] == 2
        filtered = checked(
            owner.get(academic_history, params={"year_id": following["id"], "outcome": "passed"})
        )
        assert filtered["items"] == official["items"][:1]
        assert checked(owner.get(f"{academic_history}/placements"))["items"][1] == history[0]
        exported = owner.post(f"{academic_history}/export", params={"year_id": following["id"]})
        assert exported.status_code == 200 and exported.headers["content-type"].startswith("text/csv")
        exported_rows = list(csv.DictReader(StringIO(exported.text)))
        assert len(exported_rows) == 1 and exported_rows[0]["Course code"] == "DB300"
        assert exported_rows[0]["Result percentage"] == "92.00"
        other = checked(owner.post(f"{root}/directory/institution", json={"name": "Other college"}), 201)
        icms.member(
            owner, root, "academic-history-reader", ["student.history.read"], "institution", institution
        )
        icms.member(owner, root, "out-of-scope-history", ["student.history.read"], "institution", other["id"])
        with icms.client("academic-history-reader") as historian:
            assert checked(historian.get(academic_history)) == official
            assert checked(historian.get(f"{academic_history}/placements"))["items"][1] == history[0]
            checked(historian.post(f"{academic_history}/export"), 403)
        with icms.client("out-of-scope-history") as outsider:
            checked(outsider.get(academic_history), 404)
            checked(outsider.get(f"{academic_history}/placements"), 404)
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]
        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.execute(delete(CurrentPlacement).where(CurrentPlacement.student_id == first))
            session.rollback()
            if session.get_bind().dialect.name == "postgresql":
                set_tenant(session, uid())
                assert session.scalar(select(Rollover.id).where(Rollover.id == run["id"])) is None
                assert (
                    session.scalar(
                        select(CurrentPlacement.student_id).where(CurrentPlacement.student_id == first)
                    )
                    is None
                )

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, utcnow
from backend.app.teaching.electives import ElectiveBasket, ElectiveBasketCourse
from backend.app.teaching.models import Registration
from backend.tests.conftest import checked
from backend.tests.test_assessments import OWNER, TEMPLATE, registration, setup_assessment_offering
from backend.tests.test_course_results import publish_assessment
from backend.tests.test_progression import prepare_results, template
from backend.tests.test_teaching import insert_placed_student


def test_elective_baskets_bound_choice_and_require_official_passes(icms):
    root, group, institution, section, core_offering = setup_assessment_offering(icms)
    _, foreign_group = icms.group("Separate elective group", "outside-elective-owner")
    student = insert_placed_student(icms, group, institution, section["id"], OWNER, "EL-101")
    teaching = f"{root}/teaching"
    graduation = f"{root}/students/{student}/graduation"
    with icms.client(OWNER) as owner:
        core = checked(owner.get(f"{root}/directory/course"))["items"][0]
        options = [
            checked(
                owner.post(
                    f"{root}/directory/course",
                    json={
                        "parent_id": core["parent_id"],
                        "name": name,
                        "code": code,
                        "credits": "3.00",
                    },
                ),
                201,
            )["id"]
            for name, code in (("Search Engines", "DB401"), ("Distributed Databases", "DB402"))
        ]
        original = checked(owner.get(f"{teaching}/sections/{section['id']}/curricula"))["items"][0]
        assert original["elective_baskets"] == []
        basket = {
            "name": "Data systems",
            "minimum_passes": 1,
            "maximum_per_section": 1,
            "course_ids": options,
        }
        courses = [
            {"course_id": core["id"]},
            *[{"course_id": option, "required": False} for option in options],
        ]
        request = {
            "regulation_id": original["regulation_id"],
            "title": "Computing electives",
            "expected_version": 1,
            "courses": courses,
        }
        for invalid in (
            [basket | {"course_ids": [options[0], core["id"]]}],
            [basket | {"course_ids": [options[0], options[0]]}],
            [basket | {"minimum_passes": 3}],
            [basket | {"maximum_per_section": 3}],
            [basket, basket | {"name": "Another basket"}],
        ):
            checked(owner.post(f"{teaching}/curricula", json=request | {"elective_baskets": invalid}), 422)
        current = checked(
            owner.post(f"{teaching}/curricula", json=request | {"elective_baskets": [basket]}), 201
        )
        [saved] = current["elective_baskets"]
        assert saved == basket | {"id": saved["id"], "course_ids": sorted(options)}
        assert (
            checked(owner.get(f"{teaching}/curricula", params={"regulation_id": original["regulation_id"]}))[
                "items"
            ][0]
            == current
        )
        offerings = [
            checked(
                owner.post(
                    f"{teaching}/offerings",
                    json={
                        "section_id": section["id"],
                        "curriculum_id": current["id"],
                        "course_id": option,
                        "capacity": 30,
                    },
                ),
                201,
            )
            for option in options
        ]
        for offering in offerings:
            assert offering["elective_basket"] == {
                key: value for key, value in saved.items() if key != "course_ids"
            }

        roles = ["approval.read", "approval.decide", "assessment.read", "graduation.read"]
        icms.member(
            owner, root, "electives-verifier", roles + ["assessment.verify"], "institution", institution
        )
        icms.member(owner, root, "electives-approver", roles, "institution", institution)
        outside = checked(
            owner.post(f"{root}/directory/institution", json={"name": "Outside elective campus"}), 201
        )
        icms.member(
            owner, root, "electives-foreign-registrar", ["academic.register"], "institution", outside["id"]
        )
        with icms.client("electives-foreign-registrar") as stranger:
            checked(
                stranger.put(
                    f"{teaching}/offerings/{offerings[0]['id']}/registrations/{student}",
                    json={"registered": True},
                ),
                404,
            )
        urls = [f"{teaching}/offerings/{offer['id']}" for offer in offerings]
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(
                pool.map(
                    lambda url: owner.put(f"{url}/registrations/{student}", json={"registered": True}), urls
                )
            )
        assert sorted(response.status_code for response in responses) == [200, 409]
        winner = 0 if responses[0].status_code == 200 else 1
        loser = 1 - winner
        assert "Data systems" in responses[loser].text
        assert checked(owner.get(f"{urls[loser]}/students")) == []
        chosen = f"{urls[winner]}/registrations/{student}"
        alternative = f"{urls[loser]}/registrations/{student}"
        checked(owner.put(chosen, json={"registered": True}))
        with Session(icms.app.state.engine) as session:
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.add(
                    Registration(
                        offering_id=offerings[loser]["id"], student_id=student, registered_at=utcnow()
                    )
                )
                session.flush()
            session.rollback()
            set_tenant(session, group)
            with pytest.raises(IntegrityError):
                session.execute(
                    update(ElectiveBasket).where(ElectiveBasket.id == saved["id"]).values(name="Changed")
                )
            session.rollback()
            if session.get_bind().dialect.name == "postgresql":
                set_tenant(session, foreign_group)
                assert session.get(ElectiveBasket, saved["id"]) is None
                assert (
                    session.scalars(
                        select(ElectiveBasketCourse).where(ElectiveBasketCourse.basket_id == saved["id"])
                    ).all()
                    == []
                )

        checked(owner.put(chosen, json={"registered": False}))
        checked(owner.put(alternative, json={"registered": True}))
        checked(owner.put(chosen, json={"registered": True}), 409)
        registration(owner, root, core_offering, student)
        checked(owner.post(f"{root}/approvals/templates", json=TEMPLATE), 201)
        template(owner, root, "graduation")
        checked(
            owner.put(
                f"{graduation}/policy",
                json={
                    "version": 0,
                    "credential": "Computing Diploma",
                    "curriculum_id": current["id"],
                    "minimum_credits": "3.25",
                },
            )
        )
        award = {"award_date": utcnow().date().isoformat(), "policy_version": 1}
        with icms.client("electives-verifier") as verifier, icms.client("electives-approver") as approver:
            core_result = publish_assessment(
                owner, verifier, approver, root, core_offering, "Core examination", "100", {student: "85"}
            )
            prepare_results(owner, approver, root, core_offering, core_result)
            held = checked(owner.get(graduation))["eligibility"]
            assert held["earned_credits"] == "3.25"
            assert not held["eligible"] and held["missing_required_codes"] == []
            assert held["elective_baskets"] == [
                {"id": saved["id"], "name": basket["name"], "minimum_passes": 1, "published_passes": 0}
            ]
            checked(owner.post(f"{graduation}/requests", json=award), 409)
            elective = offerings[loser]["id"]
            elective_result = publish_assessment(
                owner, verifier, approver, root, elective, "Elective examination", "100", {student: "87"}
            )
            prepare_results(owner, approver, root, elective, elective_result, publish_template=False)
            eligible = checked(owner.get(graduation))["eligibility"]
            assert eligible["eligible"] and eligible["elective_baskets"][0]["published_passes"] == 1
        record = checked(owner.post(f"{graduation}/requests", json=award), 201)
        assert record["elective_baskets"] == eligible["elective_baskets"]
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

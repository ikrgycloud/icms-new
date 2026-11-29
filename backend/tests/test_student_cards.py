from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, utcnow
from backend.app.students import card_router
from backend.app.students.cards import StudentIdCard
from backend.tests.conftest import checked
from backend.tests.test_progression import template
from backend.tests.test_standing import perform_change
from backend.tests.test_teaching import insert_placed_student, teaching_fixture


def test_student_id_issue_holds_revocation_and_verification(icms, monkeypatch):
    root, group, college, _, section, _ = teaching_fixture(icms, "ID card group", "card-owner")
    foreign_root, foreign_group = icms.group("Different group", "foreign-card-owner")
    institution = college["id"]
    student = insert_placed_student(icms, group, institution, section["id"], "card-owner", "CARD-101")
    url = f"{root}/students/{student}/id-cards"
    verify = f"{root}/student-cards/verify"
    now = utcnow()
    today = now.date().isoformat()
    valid_until = (now.date() + timedelta(days=30)).isoformat()

    with icms.client("card-owner") as owner:
        template(owner, root, "student-standing")
        icms.member(owner, root, "card-verifier", ["student.card.verify"], "institution", institution)
        icms.member(
            owner,
            root,
            "card-standing-reviewer",
            ["student.standing.read", "approval.read", "approval.decide"],
            "institution",
            institution,
        )
        other = checked(owner.post(f"{root}/directory/institution", json={"name": "Other college"}), 201)
        icms.member(
            owner,
            root,
            "outside-card-verifier",
            ["student.card.verify", "student.card.read", "student.card.issue"],
            "institution",
            other["id"],
        )
        checked(owner.post(url, json={"valid_until": "2000-01-01"}), 422)
        short = checked(owner.post(url, json={"valid_until": today}))
        checked(owner.post(url, json={"valid_until": valid_until}), 409)
        assert checked(owner.post(verify, json={"number": short["number"]}))["status"] == "valid"
        monkeypatch.setattr(card_router, "utcnow", lambda: now + timedelta(days=1))
        assert checked(owner.post(verify, json={"number": short["number"]}))["status"] == "expired"

        with ThreadPoolExecutor(max_workers=2) as pool:
            issued = list(
                pool.map(lambda _: checked(owner.post(url, json={"valid_until": valid_until})), range(2))
            )
        assert issued[0] == issued[1] and issued[0]["number"] != short["number"]
        current = issued[0]
        assert current["student_name"] == "CARD-101" and current["status"] == "valid"
        history = checked(owner.get(url))
        assert history["current_card"] == current
        assert history["items"][1]["status"] == "revoked"
        assert history["items"][1]["revocation_reason"] == "Replaced after expiry"
        number = current["number"]
        formatted_number = f"{number[:4]} {number[4:8]}-{number[8:]}".lower()
        with icms.client("card-verifier") as verifier:
            result = checked(verifier.post(verify, json={"number": formatted_number}))
            assert result["status"] == "valid" and result["registration_number"] == "CARD-101"
            assert "revocation_reason" not in result
            checked(verifier.get(url), 403)
            checked(verifier.post(url, json={"valid_until": valid_until}), 403)
        with icms.client("outside-card-verifier") as outside:
            checked(outside.get(url), 404)
            checked(outside.post(verify, json={"number": number}), 404)
        with icms.client("foreign-card-owner") as outside:
            checked(outside.post(verify, json={"number": number}), 404)
            checked(outside.post(f"{foreign_root}/student-cards/verify", json={"number": number}), 404)

        standing = f"{root}/students/{student}/standing"
        with icms.client("card-standing-reviewer") as reviewer:
            perform_change(owner, reviewer, root, standing, "suspend", 0)
            assert checked(owner.post(verify, json={"number": number}))["status"] == "on_hold"
            checked(owner.post(url, json={"valid_until": valid_until}), 409)
            perform_change(owner, reviewer, root, standing, "reinstate", 1)
        assert checked(owner.post(verify, json={"number": number}))["status"] == "valid"
        revoke_url = f"{url}/revoke?number={number}"
        reason = {"reason": "Card reported lost"}
        revoked = checked(owner.post(revoke_url, json=reason))
        assert revoked == checked(owner.post(revoke_url, json=reason)) and revoked["status"] == "revoked"
        assert checked(owner.post(verify, json={"number": number}))["status"] == "revoked"
        assert checked(owner.get(url))["current_card"] is None
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

    with Session(icms.app.state.engine) as session:
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.execute(
                update(StudentIdCard).where(StudentIdCard.number == number).values(student_name="Altered")
            )
        session.rollback()
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, foreign_group)
            assert session.get(StudentIdCard, number) is None

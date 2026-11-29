from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import set_tenant, uid, utcnow
from backend.app.students.models import StudentContact, StudentProfile
from backend.tests.conftest import checked
from backend.tests.test_teaching import insert_placed_student


def test_protected_profiles_and_contacts(icms):
    root, group = icms.group("Profile group", "profile-owner")
    foreign_root, foreign_group = icms.group("Another group", "foreign-profile-owner")
    with icms.client("profile-owner") as owner:
        college = checked(owner.post(f"{root}/directory/institution", json={"name": "First college"}), 201)[
            "id"
        ]
        other_college = checked(
            owner.post(f"{root}/directory/institution", json={"name": "Other college"}), 201
        )["id"]
        student = insert_placed_student(icms, group, college, None, "profile-owner", "PROFILE-01")
        other = insert_placed_student(icms, group, college, None, "profile-owner", "PROFILE-02")
        url = f"{root}/students/{student}/profile"
        initial = checked(owner.get(url))
        assert (initial["email"], initial["version"], initial["contacts"]) == (
            "profile-01@example.com",
            0,
            [],
        )
        icms.member(owner, root, "registry-staff", ["student.read"], "institution", college)
        icms.member(owner, root, "profile-reader", ["student.profile.read"], "institution", college)
        icms.member(
            owner,
            root,
            "other-profile-editor",
            ["student.profile.read", "student.profile.manage"],
            "institution",
            other_college,
        )
        with icms.client("registry-staff") as registry:
            assert "email" not in checked(registry.get(f"{root}/students"))["items"][0]
            checked(registry.get(url), 403)
        with icms.client("profile-reader") as reader:
            assert checked(reader.get(url)) == initial
            checked(reader.patch(url, json={"version": 0, "phone": "123456789"}), 403)
        with icms.client("other-profile-editor") as outsider:
            checked(outsider.get(url), 404)
            checked(outsider.patch(url, json={"version": 0, "phone": "123456789"}), 404)
        with icms.client("foreign-profile-owner") as foreign:
            checked(foreign.get(url), 404)
            checked(foreign.get(f"{foreign_root}/students/{student}/profile"), 404)

        checked(owner.patch(url, json={"version": 0, "birth_date": "2999-01-01"}), 422)
        checked(owner.patch(url, json={"version": 0, "phone": "123"}), 422)
        personal = {
            "version": 0,
            "preferred_name": "Testing Student",
            "birth_date": "2006-02-10",
            "address": "12 Sample Avenue",
            "email": "test-student@example.com",
        }
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(lambda _: owner.patch(url, json=personal), range(2)))
        assert sorted(response.status_code for response in responses) == [204, 409]
        profile = checked(owner.get(url))
        assert profile["version"] == 1 and profile["email"] == personal["email"]
        assert profile["legal_name"] == "PROFILE-01" and profile["birth_date"] == "2006-02-10"

        contact = {
            "version": 1,
            "kind": "guardian",
            "name": "Test Guardian",
            "relationship": "Parent",
            "email": "test-guardian@example.com",
            "is_primary": True,
        }
        checked(owner.post(f"{url}/contacts", json=contact | {"kind": "emergency"}), 422)
        first = checked(owner.post(f"{url}/contacts", json=contact), 201)
        second = checked(
            owner.post(f"{url}/contacts", json=contact | {"version": 2, "name": "Second Guardian"}), 201
        )
        emergency = checked(
            owner.post(
                f"{url}/contacts",
                json=contact
                | {
                    "version": 3,
                    "kind": "emergency",
                    "phone": "+1 202 555 0147",
                    "name": "Emergency Contact",
                },
            ),
            201,
        )
        should_be_primary = {item["id"] for item in checked(owner.get(url))["contacts"] if item["is_primary"]}
        assert should_be_primary == {second["id"], emergency["id"]}

        other_url = f"{root}/students/{other}/profile"
        checked(owner.put(f"{other_url}/contacts/{first['id']}", json=contact | {"version": 0}), 404)
        created_for_other = checked(owner.post(f"{other_url}/contacts", json=contact | {"version": 0}), 201)
        assert checked(owner.get(other_url))["email"] == "profile-02@example.com"
        assert checked(owner.get(other_url))["contacts"] == [created_for_other]
        checked(
            owner.put(
                f"{url}/contacts/{first['id']}",
                json=contact | {"version": 4, "kind": "emergency", "phone": emergency["phone"]},
            ),
            422,
        )
        checked(
            owner.put(
                f"{url}/contacts/{first['id']}", json=contact | {"version": 4, "relationship": "Guardian"}
            ),
            204,
        )
        checked(owner.delete(f"{url}/contacts/{first['id']}", params={"version": 4}), 409)
        current = checked(owner.get(url))
        assert current["version"] == 5 and current["contacts"][1]["id"] == first["id"]
        assert current["contacts"][1]["relationship"] == "Guardian" and current["contacts"][1]["is_primary"]
        checked(owner.delete(f"{url}/contacts/{first['id']}", params={"version": 5}), 204)
        assert len(checked(owner.get(url))["contacts"]) == 2

        audit = owner.get(f"{root}/audit", params={"limit": 100})
        entries = [item for item in checked(audit)["items"] if item["entity_id"] == student]
        assert len(entries) == 6
        assert "Test Guardian" not in audit.text and personal["email"] not in audit.text
        assert personal["address"] not in audit.text and checked(owner.post(f"{root}/audit/verify"))["valid"]

    with Session(icms.app.state.engine) as session:
        set_tenant(session, group)
        with pytest.raises(IntegrityError):
            session.add(
                StudentProfile(
                    student_id=uid(), group_id=group, institution_id=college, version=1, updated_at=utcnow()
                )
            )
            session.flush()
        session.rollback()
        if session.get_bind().dialect.name == "postgresql":
            set_tenant(session, foreign_group)
            assert session.scalar(select(StudentProfile).where(StudentProfile.student_id == student)) is None
            assert session.get(StudentContact, emergency["id"]) is None

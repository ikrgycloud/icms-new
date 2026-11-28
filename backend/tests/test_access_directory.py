from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from backend.app.audit.models import AuditEntry
from backend.app.core.database import set_tenant, uid
from backend.app.identity.models import Role
from backend.tests.conftest import API, ORIGIN, checked, sign_in


def test_scope_boundaries_role_switch_and_revocation(icms):
    alpha, gid = icms.group("Alpha Education", "alpha-admin")
    beta, _ = icms.group("Beta Education", "beta-admin")
    with icms.client("alpha-admin") as owner, icms.client("beta-admin") as other:
        institution = checked(
            owner.post(f"{alpha}/directory/institution", json={"name": "Alpha College"}), 201
        )
        another = checked(owner.post(f"{alpha}/directory/institution", json={"name": "Another College"}), 201)
        foreign = checked(other.post(f"{beta}/directory/institution", json={"name": "Beta College"}), 201)
        camp = checked(
            owner.post(
                f"{alpha}/directory/campus",
                json={
                    "name": "Main",
                    "parent_id": institution["id"],
                },
            ),
            201,
        )
        _, edit, assignment = icms.member(
            owner, alpha, "campus-editor", ["directory.read", "directory.write"], "campus", camp["id"]
        )
        registry = checked(owner.get(f"{alpha}/access"))
        user = next(item for item in registry["users"] if item["username"] == "campus-editor")
        view = checked(
            owner.post(
                f"{alpha}/access/roles",
                json={
                    "name": "Institution reader",
                    "permissions": [
                        "directory.read",
                    ],
                },
            ),
            201,
        )
        expired = datetime.now(UTC) - timedelta(days=3)
        checked(
            owner.post(
                f"{alpha}/access/grants",
                json={
                    "role_id": view["id"],
                    "user_id": user["id"],
                    "scope_kind": "group",
                    "scope_id": gid,
                    "starts_at": expired.isoformat(),
                    "ends_at": (expired + timedelta(days=1)).isoformat(),
                },
            ),
            201,
        )
        reader = checked(
            owner.post(
                f"{alpha}/access/grants",
                json={
                    "role_id": view["id"],
                    "user_id": user["id"],
                    "scope_kind": "institution",
                    "scope_id": another["id"],
                },
            ),
            201,
        )
        checked(
            owner.post(
                f"{alpha}/access/grants",
                json={
                    "role_id": edit["id"],
                    "user_id": user["id"],
                    "scope_kind": "institution",
                    "scope_id": foreign["id"],
                },
            ),
            404,
        )
        with icms.client("campus-editor") as member:
            available = checked(member.get(f"{API}/auth/session"))["access"]
            assert {item["id"] for item in available} == {reader["id"], assignment["id"]}
            campus_role = ORIGIN | {"X-ICMS-Grant": assignment["id"]}
            read_role = ORIGIN | {"X-ICMS-Grant": reader["id"]}
            assert checked(member.get(f"{alpha}/directory/campus", headers=campus_role))["total"] == 1
            assert (
                checked(member.get(f"{alpha}/directory/institution", headers=read_role))["items"][0]["id"]
                == another["id"]
            )
            checked(member.get(f"{alpha}/directory/institution", headers=campus_role), 404)
            checked(member.get(f"{beta}/directory/institution", headers=read_role), 404)
            checked(
                member.post(f"{alpha}/directory/institution", headers=read_role, json={"name": "Denied"}), 403
            )
            checked(member.get(f"{alpha}/audit", headers=campus_role), 403)
            checked(
                member.patch(
                    f"{alpha}/directory/campus/{camp['id']}",
                    headers=campus_role,
                    json={"version": 1, "active": False},
                ),
                403,
            )
            checked(
                member.post(
                    f"{alpha}/directory/department",
                    headers=campus_role,
                    json={
                        "name": "Computing",
                        "parent_id": camp["id"],
                    },
                ),
                201,
            )
            checked(owner.delete(f"{alpha}/access/grants/{assignment['id']}"), 204)
            checked(member.get(f"{alpha}/directory/campus", headers=campus_role), 403)
            checked(owner.patch(f"{alpha}/access/users/{user['id']}", json={"active": False}))
            checked(member.get(f"{API}/auth/session"), 401)


def test_directory_versions_csrf_and_audit_integrity(icms):
    root, gid = icms.group("Registry Group", "registry-admin")
    with icms.client("registry-admin") as user:
        user.headers.clear()
        checked(user.post(f"{root}/directory/institution", json={"name": "No origin"}), 403)
        checked(
            user.post(
                f"{root}/directory/institution",
                json={"name": "Wrong origin"},
                headers={"Origin": "https://other.example"},
            ),
            403,
        )
        user.headers.update(ORIGIN)
        institution = checked(
            user.post(f"{root}/directory/institution", json={"name": "Design College"}), 201
        )
        checked(user.post(f"{root}/directory/institution", json={"name": "Design College"}), 409)
        current = checked(
            user.patch(
                f"{root}/directory/institution/{institution['id']}",
                json={
                    "version": institution["version"],
                    "name": "New name",
                    "active": False,
                },
            )
        )
        assert current["version"] == 2
        checked(
            user.patch(
                f"{root}/directory/institution/{institution['id']}", json={"version": 1, "name": "Stale"}
            ),
            409,
        )
        checked(
            user.post(f"{root}/directory/campus", json={"parent_id": institution["id"], "name": "Blocked"}),
            409,
        )
        assert checked(user.get(f"{root}/directory/institution?status=suspended&q=New"))["total"] == 1
        events = checked(user.get(f"{root}/audit"))
        change = events["items"][0]
        assert change["data"]["before"]["name"] == "Design College"
        assert change["data"]["after"]["active"] is False
        assert checked(user.post(f"{root}/audit/verify")) == {"valid": True, "checked": len(events["items"])}
        with Session(icms.app.state.engine) as db:
            set_tenant(db, gid)
            try:
                db.execute(update(AuditEntry).where(AuditEntry.group_id == gid).values(action="rewritten"))
            except DBAPIError:
                db.rollback()
            else:
                raise AssertionError("The audit integrity trigger allowed a rewrite")
        cookie = user.cookies.get("icms_session")
        checked(user.delete(f"{API}/auth/session"), 204)
        user.cookies.set("icms_session", cookie)
        checked(user.get(f"{API}/auth/session"), 401)


def test_parallel_writes_preserve_audit_chain_and_rls(icms):
    root, group_id = icms.group("Parallel Group", "parallel-admin")
    alternate, alternate_id = icms.group("Alternate Group", "alternate-admin")
    with icms.client("parallel-admin") as user, icms.client("alternate-admin") as other:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(
                pool.map(
                    lambda n: user.post(f"{root}/directory/institution", json={"name": f"College {n}"}),
                    range(8),
                )
            )
        for result in results:
            checked(result, 201)
        assert checked(user.post(f"{root}/audit/verify")) == {"valid": True, "checked": 10}
        assert checked(other.post(f"{alternate}/audit/verify")) == {"valid": True, "checked": 2}
    if icms.app.state.engine.dialect.name == "postgresql":
        with Session(icms.app.state.engine) as db:
            assert db.scalar(select(func.count(AuditEntry.sequence))) == 0
            set_tenant(db, group_id)
            assert set(db.scalars(select(AuditEntry.group_id))) == {group_id}
            role = Role(id=uid(), name="Forbidden", group_id=alternate_id, permissions=["directory.read"])
            db.add(role)
            try:
                db.flush()
            except DBAPIError:
                db.rollback()
            else:
                raise AssertionError("The database allowed a write outside the active tenant")
            db.commit()
            assert db.scalar(select(func.count(AuditEntry.sequence))) == 0


def test_sign_in_throttles_and_hides_passwords(icms):
    with icms.client() as user:
        submitted = "ephemeral-validation-value"
        result = user.post(
            f"{API}/auth/session", json={"username": "unknown", "password": submitted, "other": 1}
        )
        checked(result, 422)
        assert submitted not in result.text
        for index in range(11):
            result = user.post(f"{API}/auth/session", json={"username": "unknown", "password": submitted})
            assert result.status_code == (401 if index < 10 else 429)
        assert result.headers["Retry-After"]
        sign_in(user, "platform-admin")
        assert "HttpOnly" in user.delete(f"{API}/auth/session").headers["set-cookie"]

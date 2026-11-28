from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.academics.models import AcademicYear
from backend.app.core.database import set_tenant
from backend.tests.conftest import checked


def academic_hierarchy(client, root, institution, name="2026–27"):
    parent = institution["id"]
    records = {}
    for kind, label in [
        ("campus", "Main campus"),
        ("department", "Applied studies"),
        ("program", "Bachelor of Computing"),
        ("regulation", "2026 regulations"),
    ]:
        records[kind] = checked(
            client.post(f"{root}/directory/{kind}", json={"parent_id": parent, "name": label}), 201
        )
        parent = records[kind]["id"]
    records["year"] = checked(
        client.post(
            f"{root}/directory/academic-year",
            json={
                "parent_id": parent,
                "name": name,
                "starts_on": "2026-07-01",
                "ends_on": "2027-06-30",
            },
        ),
        201,
    )
    return records


def test_academic_catalog_calendar_and_tenant_isolation(icms):
    home, home_id = icms.group("Academic Group", "academic-owner")
    foreign, _ = icms.group("Other Group", "other-owner")
    with icms.client("academic-owner") as owner, icms.client("other-owner") as outsider:
        college = checked(owner.post(f"{home}/directory/institution", json={"name": "Main college"}), 201)
        sibling = checked(owner.post(f"{home}/directory/institution", json={"name": "Sibling college"}), 201)
        other_college = checked(
            outsider.post(f"{foreign}/directory/institution", json={"name": "Other college"}), 201
        )
        registry = academic_hierarchy(owner, home, college)
        sibling_registry = academic_hierarchy(owner, home, sibling, "2027–28")
        other_registry = academic_hierarchy(outsider, foreign, other_college)
        year = registry["year"]
        department = registry["department"]
        program = registry["program"]
        term_data = {
            "name": "Semester 1",
            "parent_id": year["id"],
            "starts_on": "2026-07-01",
            "ends_on": "2026-12-18",
        }
        checked(owner.post(f"{home}/directory/semester", json=term_data | {"starts_on": "2026-06-20"}), 422)
        checked(
            owner.post(
                f"{home}/directory/semester", json=term_data | {"parent_id": other_registry["year"]["id"]}
            ),
            404,
        )
        term = checked(owner.post(f"{home}/directory/semester", json=term_data), 201)
        checked(
            owner.post(f"{home}/directory/section", json={"parent_id": term["id"], "name": "Section A"}), 201
        )
        checked(
            owner.patch(
                f"{home}/directory/academic-year/{year['id']}",
                json={
                    "version": year["version"],
                    "ends_on": "2026-10-01",
                },
            ),
            409,
        )

        icms.member(
            owner,
            home,
            "academic-editor",
            ["directory.read", "directory.write"],
            "department",
            department["id"],
        )
        with icms.client("academic-editor") as editor:
            course = {
                "parent_id": program["id"],
                "name": "Database Design",
                "code": "db301",
                "credits": "3.75",
            }
            checked(editor.post(f"{home}/directory/course", json=course | {"credits": "3.751"}), 422)
            created = checked(editor.post(f"{home}/directory/course", json=course), 201)
            assert created["code"] == "DB301" and created["credits"] == "3.75"
            checked(
                editor.post(
                    f"{home}/directory/course", json=course | {"name": "Another course", "code": "DB301"}
                ),
                409,
            )
            checked(
                editor.post(
                    f"{home}/directory/course", json=course | {"parent_id": sibling_registry["program"]["id"]}
                ),
                404,
            )
            assert checked(editor.get(f"{home}/directory/course?q=db301"))["total"] == 1
            assert checked(editor.get(f"{home}/directory/academic-year"))["total"] == 1
            assert checked(editor.get(f"{home}/directory/section?year={year['id']}"))["total"] == 1
            assert (
                checked(editor.get(f"{home}/directory/section?year={sibling_registry['year']['id']}"))[
                    "total"
                ]
                == 0
            )
        assert checked(owner.post(f"{home}/audit/verify"))["valid"]
        assert checked(outsider.get(f"{foreign}/directory/course"))["total"] == 0
    if icms.app.state.engine.dialect.name == "postgresql":
        with Session(icms.app.state.engine) as session:
            assert session.scalars(select(AcademicYear.id)).all() == []
            set_tenant(session, home_id)
            assert set(session.scalars(select(AcademicYear.id))) == {
                year["id"],
                sibling_registry["year"]["id"],
            }


def test_concurrent_term_creation_and_year_change_preserve_calendar_bounds(icms):
    root, _ = icms.group("Calendar Group", "calendar-owner")
    with icms.client("calendar-owner") as owner:
        college = checked(owner.post(f"{root}/directory/institution", json={"name": "Main college"}), 201)
        year = academic_hierarchy(owner, root, college)["year"]
        url = f"{root}/directory/academic-year/{year['id']}"
        with ThreadPoolExecutor(max_workers=2) as pool:
            term = pool.submit(
                owner.post,
                f"{root}/directory/semester",
                json={
                    "parent_id": year["id"],
                    "name": "Term 1",
                    "starts_on": "2026-07-01",
                    "ends_on": "2026-12-20",
                },
            )
            year_change = pool.submit(owner.patch, url, json={"version": 1, "ends_on": "2026-09-30"})
            outcomes = term.result().status_code, year_change.result().status_code
        assert outcomes in {(201, 409), (422, 200)}
        assert checked(owner.post(f"{root}/audit/verify"))["valid"]

"""Explicit development-only generator. All people and institutions here are synthetic."""

import argparse
import json
import os
import secrets
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import Request

from backend.app.academics.models import AcademicYear, Course, Regulation, Section, Semester
from backend.app.academics.placement import active_section_choices
from backend.app.admissions.models import Application, Student
from backend.app.audit.service import record
from backend.app.cli import require_migrations
from backend.app.core.config import Settings
from backend.app.core.database import make_engine, set_tenant, uid
from backend.app.directory.models import Campus, Department, Group, Institution, Program, School
from backend.app.governance.models import Approval, Decision, Template
from backend.app.governance.service import (
    ACADEMIC_ROLLOVER,
    ASSESSMENT_RESULTS,
    ATTENDANCE_CORRECTION,
    COURSE_COMPLETION,
    GRADUATION,
    ROLLOVER_REVERSAL,
    SECTION_PLACEMENT,
    STUDENT_STANDING,
)
from backend.app.identity.models import Grant, Role, User
from backend.app.identity.permissions import Permission

INSTITUTIONS = {
    "Aster Education Group": [
        ("Aster Institute of Technology", "Engineering college", "Bengaluru"),
        ("Meridian School of Management", "Business school", "Hyderabad"),
        ("Northbridge College of Pharmacy", "Pharmacy college", "Pune"),
        ("Summit College of Arts & Science", "Degree college", "Mysuru"),
    ],
    "Cedar Learning Trust": [
        ("Cedar College of Engineering", "Engineering college", "Kochi"),
        ("Lakeside School of Health Sciences", "Health sciences college", "Coimbatore"),
    ],
}


def create_account(session, credentials, username, role, group_id=None):
    from backend.app.identity.session import ph

    password = secrets.token_urlsafe(22)
    credentials[username] = password
    row = User(id=uid(), username=username, password_hash=ph.hash(password), group_id=group_id, role=role)
    session.add(row)
    session.flush()
    return row


def sample_academics(session, program):
    regulation = Regulation(id=uid(), program_id=program.id, name="2026 Academic Regulations")
    session.add(regulation)
    session.flush()
    year = AcademicYear(
        id=uid(),
        regulation_id=regulation.id,
        name="2026–27",
        starts_on=date(2026, 7, 1),
        ends_on=date(2027, 6, 30),
    )
    session.add(year)
    session.flush()
    term = Semester(
        id=uid(),
        academic_year_id=year.id,
        name="Semester 1",
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 12, 18),
    )
    second_term = Semester(
        id=uid(),
        academic_year_id=year.id,
        name="Semester 2",
        starts_on=date(2027, 1, 4),
        ends_on=date(2027, 6, 25),
    )
    session.add_all([term, second_term])
    session.flush()
    session.add_all(
        [
            Section(id=uid(), semester_id=term.id, name="Section A"),
            Section(id=uid(), semester_id=second_term.id, name="Section B"),
            Course(
                id=uid(),
                program_id=program.id,
                name="Programming Foundations",
                code="CS101",
                credits=Decimal("4.00"),
            ),
            Course(
                id=uid(),
                program_id=program.id,
                name="Applied Mathematics",
                code="MA101",
                credits=Decimal("3.50"),
            ),
        ]
    )


def sample_campuses(session, request, actor, group, institution):
    campus = Campus(
        id=uid(), institution_id=institution.id, name=f"{institution.city} Main Campus", city=institution.city
    )
    session.add(campus)
    session.flush()
    school = School(id=uid(), campus_id=campus.id, name="Faculty of Applied Studies")
    session.add(school)
    session.flush()
    for name, degrees in [
        ("Computer Applications", ["BCA", "MCA"]),
        ("Applied Sciences", ["BSc Applied Sciences", "MSc Applied Sciences"]),
    ]:
        department = Department(id=uid(), campus_id=campus.id, school_id=school.id, name=name)
        session.add(department)
        session.flush()
        programs = [Program(id=uid(), department_id=department.id, name=degree) for degree in degrees]
        session.add_all(programs)
        if "BCA" in degrees:
            session.flush()
            sample_academics(session, next(program for program in programs if program.name == "BCA"))
    record(
        session,
        request,
        group_id=group.id,
        actor_id=actor.id,
        role="Group Administrator",
        action="institution.created",
        entity_id=institution.id,
        institution_id=institution.id,
        data={"name": institution.name},
    )


def sample_admissions(session, request, credentials, group, institution, prefix):
    maker = create_account(session, credentials, f"{prefix}-admissions", "member", group.id)
    reviewer = create_account(session, credentials, f"{prefix}-reviewer", "member", group.id)
    maker_role = Role(
        id=uid(),
        group_id=group.id,
        name="Admissions Officer",
        permissions=[
            Permission.DIRECTORY_READ,
            Permission.ADMISSIONS_READ,
            Permission.ADMISSIONS_WRITE,
            Permission.APPROVAL_READ,
            Permission.APPROVAL_SUBMIT,
            Permission.STUDENT_READ,
        ],
    )
    checker_role = Role(
        id=uid(),
        group_id=group.id,
        name="Admissions Reviewer",
        permissions=[
            Permission.DIRECTORY_READ,
            Permission.APPROVAL_READ,
            Permission.APPROVAL_DECIDE,
            Permission.ADMISSIONS_READ,
        ],
    )
    session.add_all([maker_role, checker_role])
    session.flush()
    session.add_all(
        Grant(
            id=uid(),
            group_id=group.id,
            user_id=user.id,
            role_id=role.id,
            scope_kind="institution",
            scope_id=institution.id,
        )
        for user, role in [(maker, maker_role), (reviewer, checker_role)]
    )
    template = Template(
        id=uid(),
        group_id=group.id,
        key="admissions",
        version=1,
        name="Admissions review",
        stages=[{"label": "Application review", "role_id": checker_role.id}],
    )
    facilities = Template(
        id=uid(),
        group_id=group.id,
        key="facilities",
        version=1,
        name="Facilities request",
        stages=[{"label": "Institution review", "role_id": None}],
    )
    session.add_all([template, facilities])
    session.flush()
    initial_section = active_section_choices(session, group.id, institution.id, "")[0]["id"]
    for index, (name, status) in enumerate(
        [("Aanya Rao", "enrolled"), ("Dev Malik", "in_review"), ("Meera Sen", "draft")], 1
    ):
        case_id = uid()
        approval_id = None
        if status != "draft":
            approval = Approval(
                id=uid(),
                group_id=group.id,
                institution_id=institution.id,
                template_id=template.id,
                submitted_by=maker.id,
                title=f"Admission review · {case_id[:8].upper()}",
                status="approved" if status == "enrolled" else "pending",
                version=2 if status == "enrolled" else 1,
            )
            session.add(approval)
            session.flush()
            approval_id = approval.id
            if status == "enrolled":
                session.add(
                    Decision(
                        id=uid(),
                        group_id=group.id,
                        request_id=approval_id,
                        actor_id=reviewer.id,
                        stage=0,
                        role=checker_role.name,
                        action="approve",
                        reason="Synthetic application review completed.",
                    )
                )
        session.add(
            Application(
                id=case_id,
                group_id=group.id,
                institution_id=institution.id,
                applicant_name=name,
                email=f"{prefix}.applicant{index}@example.com",
                intake="2026–27",
                status=status,
                created_by=maker.id,
                approval_id=approval_id,
            )
        )
        session.flush()
        if status == "enrolled":
            student_id = uid()
            session.add(
                Student(
                    id=student_id,
                    group_id=group.id,
                    institution_id=institution.id,
                    application_id=case_id,
                    registration_number=f"{prefix.upper()}-26001",
                    initial_section_id=initial_section,
                )
            )
            record(
                session,
                request,
                group_id=group.id,
                actor_id=maker.id,
                role=maker_role.name,
                action="student.enrolled",
                entity_id=student_id,
                institution_id=institution.id,
            )
        else:
            record(
                session,
                request,
                group_id=group.id,
                actor_id=maker.id,
                role=maker_role.name,
                action="admissions.created",
                entity_id=case_id,
                institution_id=institution.id,
            )


def sample_attendance_review(session, credentials, group, institution, prefix):
    reviewer = create_account(session, credentials, f"{prefix}-attendance-reviewer", "member", group.id)
    role = Role(
        id=uid(),
        group_id=group.id,
        name="Attendance Reviewer",
        permissions=[Permission.APPROVAL_READ, Permission.APPROVAL_DECIDE, Permission.ATTENDANCE_READ],
    )
    session.add(role)
    session.flush()
    session.add_all(
        [
            Grant(
                id=uid(),
                group_id=group.id,
                user_id=reviewer.id,
                role_id=role.id,
                scope_kind="institution",
                scope_id=institution.id,
            ),
            Template(
                id=uid(),
                group_id=group.id,
                key=ATTENDANCE_CORRECTION,
                version=1,
                name="Attendance correction",
                stages=[{"label": "Attendance review", "role_id": role.id}],
            ),
        ]
    )


def sample_assessment_review(session, credentials, group, institution, prefix):
    review_permissions = [Permission.APPROVAL_READ, Permission.APPROVAL_DECIDE, Permission.ASSESSMENT_READ]
    roles = []
    for suffix, name, permissions in (
        ("marks-verifier", "Marks Verifier", [*review_permissions, Permission.ASSESSMENT_VERIFY]),
        ("results-approver", "Results Approver", review_permissions),
        (
            "results-reader",
            "Published Results Reader",
            [Permission.ACADEMIC_READ, Permission.ASSESSMENT_RESULTS],
        ),
    ):
        user = create_account(session, credentials, f"{prefix}-{suffix}", "member", group.id)
        role = Role(id=uid(), group_id=group.id, name=name, permissions=permissions)
        session.add(role)
        session.flush()
        roles.append(role.id)
        session.add(
            Grant(
                id=uid(),
                group_id=group.id,
                user_id=user.id,
                role_id=role.id,
                scope_kind="institution",
                scope_id=institution.id,
            )
        )
    session.add(
        Template(
            id=uid(),
            group_id=group.id,
            key=ASSESSMENT_RESULTS,
            version=1,
            name="Internal assessment results",
            stages=[
                {"label": "Marks verification", "role_id": roles[0]},
                {"label": "Result approval", "role_id": roles[1]},
            ],
        )
    )
    session.add(
        Template(
            id=uid(),
            group_id=group.id,
            key=COURSE_COMPLETION,
            version=1,
            name="Course completion",
            stages=[{"label": "Course result approval", "role_id": roles[1]}],
        )
    )


def sample_progression_review(session, credentials, group, institution, prefix):
    user = create_account(session, credentials, f"{prefix}-rollover-reviewer", "member", group.id)
    role = Role(
        id=uid(),
        group_id=group.id,
        name="Academic Workflow Reviewer",
        permissions=[
            Permission.APPROVAL_READ,
            Permission.APPROVAL_DECIDE,
            Permission.PROGRESSION_READ,
            Permission.STANDING_READ,
            Permission.GRADUATION_READ,
            Permission.SECTION_PLACEMENT_READ,
        ],
    )
    session.add(role)
    session.flush()
    session.add(
        Grant(
            id=uid(),
            group_id=group.id,
            user_id=user.id,
            role_id=role.id,
            scope_kind="institution",
            scope_id=institution.id,
        )
    )
    for key, name in (
        (ACADEMIC_ROLLOVER, "Academic rollover"),
        (ROLLOVER_REVERSAL, "Rollover reversal"),
        (STUDENT_STANDING, "Student academic standing"),
        (GRADUATION, "Academic graduation"),
        (SECTION_PLACEMENT, "Reviewed section placement"),
    ):
        session.add(
            Template(
                id=uid(),
                group_id=group.id,
                key=key,
                name=name,
                version=1,
                stages=[{"label": name + " review", "role_id": role.id}],
            )
        )


def seed(session):
    if session.scalar(select(User.id).limit(1)) or session.scalar(select(Group.id).limit(1)):
        raise SystemExit("Demo setup requires an empty, migrated development database.")
    request = Request({"type": "http", "state": {"request_id": uid()}})
    credentials = {}
    create_account(session, credentials, "platform-admin", "platform_admin")
    for group_name, records in INSTITUTIONS.items():
        prefix = group_name.split()[0].lower()
        group = Group(id=uid(), name=group_name)
        session.add(group)
        session.flush()
        set_tenant(session, group.id)
        owner = create_account(session, credentials, f"{prefix}-admin", "group_admin", group.id)
        institutions = []
        for name, category, city in records:
            institution = Institution(id=uid(), group_id=group.id, name=name, category=category, city=city)
            session.add(institution)
            session.flush()
            institutions.append(institution)
            sample_campuses(session, request, owner, group, institution)
        sample_admissions(session, request, credentials, group, institutions[0], prefix)
        sample_attendance_review(session, credentials, group, institutions[0], prefix)
        sample_assessment_review(session, credentials, group, institutions[0], prefix)
        sample_progression_review(session, credentials, group, institutions[0], prefix)
    session.commit()
    return credentials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials-file", type=Path)
    args = parser.parse_args()
    settings = Settings.load()
    if settings.auth_mode != "local":
        raise SystemExit("Demo generation is available only in local authentication mode.")
    engine = make_engine(settings.database_url)
    require_migrations(engine)
    if args.credentials_file:
        with os.fdopen(
            os.open(args.credentials_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
        ) as output:
            with Session(engine) as session:
                json.dump(seed(session), output, indent=2)
                output.write("\n")
        print(f"Local demo accounts written to {args.credentials_file}.")
    else:
        with Session(engine) as session:
            print(json.dumps(seed(session), indent=2))


if __name__ == "__main__":
    main()

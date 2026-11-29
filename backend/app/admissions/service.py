from fastapi import HTTPException
from sqlalchemy import select, update

from backend.app.admissions.models import Application
from backend.app.core.database import iso_utc


def change_application(session, row, expected_version, **values):
    result = session.scalar(
        update(Application)
        .where(
            Application.group_id == row.group_id,
            Application.id == row.id,
            Application.version == expected_version,
        )
        .values(version=Application.version + 1, **values)
        .returning(Application.id)
        .execution_options(synchronize_session=False)
    )
    if result is None:
        raise HTTPException(409, "This application changed. Reload it and try again")


def sync_approval(session, request, actor, approval, status):
    if status == "pending":
        return
    row = session.scalar(
        select(Application).where(
            Application.group_id == approval.group_id,
            Application.institution_id == approval.institution_id,
            Application.approval_id == approval.id,
            Application.status == "in_review",
        )
    )
    if row is None:
        raise HTTPException(409, "The linked application is no longer awaiting this decision")
    outcome = {"approved": "approved", "rejected": "rejected", "returned": "draft", "cancelled": "draft"}[
        status
    ]
    change_application(session, row, row.version, status=outcome)
    actor.record(
        session,
        request,
        row.group_id,
        "admissions.review_decided",
        row.id,
        institution_id=row.institution_id,
        data={"status": outcome, "approval_id": approval.id},
    )


def application_item(row, institution_name):
    return {
        "id": row.id,
        "institution_id": row.institution_id,
        "institution_name": institution_name,
        "applicant_name": row.applicant_name,
        "email": row.email,
        "intake": row.intake,
        "status": row.status,
        "version": row.version,
        "approval_id": row.approval_id,
        "created_at": iso_utc(row.created_at),
    }


def student_item(
    row,
    application,
    institution_name,
    initial_section_name,
    current_section_id=None,
    current_section_name=None,
    academic_standing="active",
):
    return {
        "id": row.id,
        "institution_id": row.institution_id,
        "institution_name": institution_name,
        "application_id": row.application_id,
        "registration_number": row.registration_number,
        "name": application.applicant_name,
        "intake": application.intake,
        "enrolled_at": iso_utc(row.enrolled_at),
        "initial_section_id": row.initial_section_id,
        "initial_section_name": initial_section_name,
        "current_section_id": current_section_id or row.initial_section_id,
        "current_section_name": current_section_name or initial_section_name,
        "academic_standing": academic_standing,
    }

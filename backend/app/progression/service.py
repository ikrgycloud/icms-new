from fastapi import HTTPException
from sqlalchemy import DateTime, String, cast, exists, func, null, select

from backend.app.admissions.models import Student
from backend.app.assessments.service import roster_query
from backend.app.core.database import insert_on_conflict, iso_utc
from backend.app.directory.catalog import Kind
from backend.app.directory.models import Institution
from backend.app.governance.models import Approval
from backend.app.identity.permissions import Permission
from backend.app.placements.models import SectionChange
from backend.app.progression.evaluation import transition_kind, transition_paths
from backend.app.progression.models import CurrentPlacement, Rollover, RolloverMember, RolloverReversal
from backend.app.progression.schemas import (
    ApprovalRollover,
    PlacementHistory,
    PolicyView,
    RolloverRow,
    RolloverView,
)
from backend.app.standing.state import current_standing
from backend.app.teaching.models import Offering, Registration
from backend.app.teaching.scope import authorized_path, path_member


def scoped_rollovers(group_id):
    return (
        select(Rollover, Approval)
        .join(Approval, (Approval.id == Rollover.id) & (Approval.group_id == Rollover.group_id))
        .where(Rollover.group_id == group_id)
    )


def rollover_context(session, actor, group_id, rollover_id, permission, *, lock=False):
    actor.require(group_id, permission)
    rows = session.execute(scoped_rollovers(group_id).where(Rollover.id == rollover_id)).one_or_none()
    if rows is None:
        raise HTTPException(404, "Rollover not found")
    rollover, approval = rows
    source, target = transition_paths(
        session,
        actor,
        group_id,
        rollover.source_section_id,
        rollover.target_section_id,
        permission,
        active=lock,
        lock=lock,
    )
    if lock:
        session.refresh(rollover)
        session.refresh(approval)
    return rollover, approval, source, target


def latest_reversal(session, rollover):
    return session.execute(
        select(RolloverReversal, Approval)
        .join(
            Approval, (Approval.id == RolloverReversal.id) & (Approval.group_id == RolloverReversal.group_id)
        )
        .where(RolloverReversal.rollover_id == rollover.id)
        .order_by(
            RolloverReversal.applied_at.is_not(None).desc(),
            Approval.status.in_(("pending", "approved")).desc(),
            Approval.submitted_at.desc(),
            Approval.id.desc(),
        )
        .limit(1)
    ).first()


def path_label(path):
    return " · ".join((path[0].name, path[1].name, path[2].name, path_member(path, Institution).name))


def reversal_view(record):
    if record is None:
        return None
    reversal, approval = record
    return {
        "id": reversal.id,
        "status": approval.status,
        "version": approval.version,
        "reason": reversal.reason,
        "applied_at": iso_utc(reversal.applied_at) if reversal.applied_at else None,
    }


def rollover_view(session, rollover, approval, source, target):
    reversal = reversal_view(latest_reversal(session, rollover))
    status = (
        "reversed"
        if reversal and reversal["applied_at"]
        else "applied"
        if rollover.applied_at
        else approval.status
    )
    outcomes = dict(
        session.execute(
            select(RolloverMember.outcome, func.count())
            .where(RolloverMember.rollover_id == rollover.id)
            .group_by(RolloverMember.outcome)
        ).all()
    )
    return RolloverView(
        id=rollover.id,
        source_section_id=rollover.source_section_id,
        target_section_id=rollover.target_section_id,
        source_name=path_label(source),
        target_name=path_label(target),
        transition=transition_kind(source, target),
        status=status,
        version=approval.version,
        applied_at=iso_utc(rollover.applied_at) if rollover.applied_at else None,
        submitted_at=iso_utc(approval.submitted_at),
        summary={key: outcomes.get(key, 0) for key in ("eligible", "held", "exception")},
        policy=PolicyView.model_validate(rollover.policy),
        reversal=reversal,
    )


def report_rows(session, rollover, view, offset):
    rows = session.execute(
        roster_query(rollover.group_id, rollover.institution_id)
        .add_columns(RolloverMember, CurrentPlacement.section_id, CurrentPlacement.rollover_id)
        .join(
            RolloverMember,
            (RolloverMember.student_id == Student.id) & (RolloverMember.rollover_id == rollover.id),
        )
        .outerjoin(CurrentPlacement, CurrentPlacement.student_id == Student.id)
        .order_by(None)
        .order_by(RolloverMember.position)
        .offset(offset)
        .limit(26)
    ).all()
    items = []
    for student_id, number, name, member, section_id, movement_id in rows[:25]:
        if member.outcome == "held":
            placement = "held"
        elif view.status == "reversed":
            placement = "reversed"
        elif not rollover.applied_at:
            placement = "pending"
        elif section_id == rollover.target_section_id and movement_id == rollover.id:
            placement = "at_destination"
        else:
            placement = "moved_on"
        items.append(
            RolloverRow(
                id=student_id,
                registration_number=number,
                name=name,
                outcome=member.outcome,
                credits=member.credits,
                backlogs=member.backlogs,
                reasons=member.reasons,
                exception_reason=member.exception_reason,
                placement=placement,
            )
        )
    return {"items": items, "has_more": len(rows) > 25, "rollover": view}


def moves_for(session, rollover, *, reversal=False):
    # Lock student rows so registration and placement changes serialize for the same student.
    affected = select(RolloverMember.student_id).where(
        RolloverMember.rollover_id == rollover.id, RolloverMember.outcome != "held"
    )
    session.execute(
        select(Student.id).where(Student.id.in_(affected)).order_by(Student.id).with_for_update()
    ).all()
    current = session.execute(
        select(
            Student.id,
            Student.initial_section_id,
            CurrentPlacement.section_id,
            CurrentPlacement.rollover_id,
            current_standing(),
        )
        .select_from(Student)
        .join(RolloverMember, RolloverMember.student_id == Student.id)
        .outerjoin(CurrentPlacement, CurrentPlacement.student_id == Student.id)
        .where(
            RolloverMember.rollover_id == rollover.id,
            RolloverMember.outcome != "held",
            Student.group_id == rollover.group_id,
            Student.institution_id == rollover.institution_id,
        )
        .order_by(Student.id)
    ).all()
    expected_section = rollover.target_section_id if reversal else rollover.source_section_id
    target_section = rollover.source_section_id if reversal else rollover.target_section_id
    for _, initial, placement, movement_id, standing in current:
        if standing == "graduated":
            raise HTTPException(409, "A graduate's reviewed placement is retained")
        if not reversal and standing != "active":
            raise HTTPException(
                409, "An approved student's academic standing changed. Prepare a fresh preview"
            )
        if (placement or initial) != expected_section or reversal and movement_id != rollover.id:
            raise HTTPException(409, "An approved student has moved. Reconcile the roster before continuing")
    if reversal and session.scalar(
        select(
            exists(
                select(Registration.student_id)
                .join(Offering, Offering.id == Registration.offering_id)
                .join(
                    RolloverMember,
                    (RolloverMember.student_id == Registration.student_id)
                    & (RolloverMember.rollover_id == rollover.id),
                )
                .where(Offering.section_id == rollover.target_section_id, RolloverMember.outcome != "held")
            )
        )
    ):
        raise HTTPException(
            409, "Destination course records exist. Reconcile them before reversing this rollover"
        )
    return [
        {"student_id": student_id, "rollover_id": rollover.id, "section_id": target_section}
        for student_id, _, _, _, _ in current
    ]


def update_placements(session, moves):
    session.flush()
    insert = insert_on_conflict(session, CurrentPlacement)
    session.execute(
        insert.on_conflict_do_update(
            index_elements=[CurrentPlacement.student_id],
            set_={
                "section_id": insert.excluded.section_id,
                "rollover_id": insert.excluded.rollover_id,
                "section_change_id": None,
            },
        ),
        moves,
    )


def linked_rollover(session, approval_id):
    rollover = session.get(Rollover, approval_id)
    if rollover is not None:
        return rollover, None
    reversal = session.get(RolloverReversal, approval_id)
    if reversal is not None:
        return session.get(Rollover, reversal.rollover_id), reversal
    return None, None


def rollover_review(session, actor, approval):
    if Permission.PROGRESSION_READ not in actor.access.permissions:
        return None
    rollover, reversal = linked_rollover(session, approval.id)
    if (
        rollover is None
        or rollover.group_id != approval.group_id
        or rollover.institution_id != approval.institution_id
    ):
        return None
    source, target = transition_paths(
        session,
        actor,
        rollover.group_id,
        rollover.source_section_id,
        rollover.target_section_id,
        Permission.PROGRESSION_READ,
        active=False,
    )
    return ApprovalRollover(
        rollover_id=rollover.id,
        source_name=path_label(source),
        target_name=path_label(target),
        student_count=rollover.student_count,
        reversal_reason=reversal.reason if reversal else None,
    )


def validate_reviewer_scope(session, actor, approval):
    rollover, _ = linked_rollover(session, approval.id)
    if rollover is None:
        return True
    return (
        Permission.PROGRESSION_READ in actor.access.permissions
        and rollover.group_id == approval.group_id
        and rollover.institution_id == approval.institution_id
    )


def placement_history(session, actor, student, permission, offset):
    rollovers = (
        select(
            Rollover.id.label("rollover_id"),
            cast(null(), String(36)).label("section_change_id"),
            Rollover.source_section_id,
            Rollover.target_section_id,
            Rollover.applied_at,
            RolloverReversal.applied_at.label("reversed_at"),
        )
        .join(RolloverMember, RolloverMember.rollover_id == Rollover.id)
        .outerjoin(
            RolloverReversal,
            (RolloverReversal.rollover_id == Rollover.id) & RolloverReversal.applied_at.is_not(None),
        )
        .where(
            RolloverMember.student_id == student.id,
            RolloverMember.outcome != "held",
            Rollover.group_id == student.group_id,
            Rollover.institution_id == student.institution_id,
            Rollover.applied_at.is_not(None),
        )
    )
    changes = select(
        cast(null(), String(36)),
        SectionChange.id,
        SectionChange.source_section_id,
        SectionChange.target_section_id,
        SectionChange.applied_at,
        cast(null(), DateTime(timezone=True)),
    ).where(
        SectionChange.student_id == student.id,
        SectionChange.group_id == student.group_id,
        SectionChange.institution_id == student.institution_id,
        SectionChange.applied_at.is_not(None),
    )
    movements = rollovers.union_all(changes).subquery()
    records = session.execute(
        select(movements)
        .order_by(
            movements.c.applied_at.desc(),
            func.coalesce(movements.c.rollover_id, movements.c.section_change_id),
        )
        .offset(offset)
        .limit(26)
    ).all()
    items = []
    for row in records[:25]:
        source = (
            authorized_path(session, actor, student.group_id, Kind.SECTION, row.source_section_id, permission)
            if row.source_section_id
            else None
        )
        target = authorized_path(
            session, actor, student.group_id, Kind.SECTION, row.target_section_id, permission
        )
        items.append(
            PlacementHistory(
                rollover_id=row.rollover_id,
                section_change_id=row.section_change_id,
                source_name=path_label(source) if source else "Unassigned",
                target_name=path_label(target),
                moved_at=iso_utc(row.applied_at),
                reversed_at=iso_utc(row.reversed_at) if row.reversed_at else None,
            )
        )
    return {"items": items, "has_more": len(records) > 25}

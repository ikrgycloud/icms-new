"""Versioned approvals and enrollment.

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('approval_templates',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('key', sa.String(length=60), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('stages', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['group_id'], ['education_groups.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('group_id', 'key', 'version'),
    sa.UniqueConstraint('id', 'group_id')
    )
    with op.batch_alter_table('approval_templates', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_approval_templates_group_id'), ['group_id'], unique=False)

    op.create_table('approval_requests',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('institution_id', sa.String(length=36), nullable=False),
    sa.Column('template_id', sa.String(length=36), nullable=False),
    sa.Column('submitted_by', sa.String(length=36), nullable=False),
    sa.Column('title', sa.String(length=160), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='pending', nullable=False),
    sa.Column('stage', sa.Integer(), server_default='0', nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'returned', 'cancelled')"),
    sa.ForeignKeyConstraint(['group_id'], ['education_groups.id'], ),
    sa.ForeignKeyConstraint(['institution_id', 'group_id'], ['institutions.id', 'institutions.group_id'], ),
    sa.ForeignKeyConstraint(['submitted_by', 'group_id'], ['users.id', 'users.group_id'], ),
    sa.ForeignKeyConstraint(['template_id', 'group_id'], ['approval_templates.id', 'approval_templates.group_id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('id', 'group_id'),
    sa.UniqueConstraint('id', 'group_id', 'institution_id')
    )
    with op.batch_alter_table('approval_requests', schema=None) as batch_op:
        batch_op.create_index('ix_approval_inbox', ['group_id', 'institution_id', 'status', 'submitted_at'], unique=False)

    op.create_table('admission_applications',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('institution_id', sa.String(length=36), nullable=False),
    sa.Column('applicant_name', sa.String(length=160), nullable=False),
    sa.Column('email', sa.String(length=200), nullable=False),
    sa.Column('intake', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='draft', nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('approval_id', sa.String(length=36), nullable=True),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'rejected', 'offered', 'accepted', 'enrolled', 'withdrawn')"),
    sa.ForeignKeyConstraint(['approval_id', 'group_id', 'institution_id'], ['approval_requests.id', 'approval_requests.group_id', 'approval_requests.institution_id'], ),
    sa.ForeignKeyConstraint(['created_by', 'group_id'], ['users.id', 'users.group_id'], ),
    sa.ForeignKeyConstraint(['institution_id', 'group_id'], ['institutions.id', 'institutions.group_id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('approval_id', 'group_id'),
    sa.UniqueConstraint('id', 'group_id', 'institution_id')
    )
    with op.batch_alter_table('admission_applications', schema=None) as batch_op:
        batch_op.create_index('ix_admissions_pipeline', ['group_id', 'institution_id', 'status', 'created_at'], unique=False)

    op.create_table('approval_decisions',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('request_id', sa.String(length=36), nullable=False),
    sa.Column('stage', sa.Integer(), nullable=False),
    sa.Column('actor_id', sa.String(length=36), nullable=False),
    sa.Column('role', sa.String(length=120), nullable=False),
    sa.Column('action', sa.String(length=20), nullable=False),
    sa.Column('reason', sa.String(length=600), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("action IN ('approve', 'reject', 'return', 'cancel')"),
    sa.ForeignKeyConstraint(['actor_id', 'group_id'], ['users.id', 'users.group_id'], ),
    sa.ForeignKeyConstraint(['request_id', 'group_id'], ['approval_requests.id', 'approval_requests.group_id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('request_id', 'group_id', 'stage')
    )
    op.create_table('student_records',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('institution_id', sa.String(length=36), nullable=False),
    sa.Column('application_id', sa.String(length=36), nullable=False),
    sa.Column('registration_number', sa.String(length=40), nullable=False),
    sa.Column('enrolled_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['application_id', 'group_id', 'institution_id'], ['admission_applications.id', 'admission_applications.group_id', 'admission_applications.institution_id'], ),
    sa.ForeignKeyConstraint(['institution_id', 'group_id'], ['institutions.id', 'institutions.group_id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('application_id'),
    sa.UniqueConstraint('group_id', 'registration_number')
    )
    with op.batch_alter_table('student_records', schema=None) as batch_op:
        batch_op.create_index('ix_students_institution', ['group_id', 'institution_id', 'registration_number'], unique=False)

    if op.get_context().dialect.name == "postgresql":
        for table in ("approval_templates", "approval_requests", "approval_decisions",
                      "admission_applications", "student_records"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            scope = "group_id = current_setting('icms.group_id', true)"
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({scope}) WITH CHECK ({scope})")


def downgrade() -> None:
    with op.batch_alter_table('student_records', schema=None) as batch_op:
        batch_op.drop_index('ix_students_institution')

    op.drop_table('student_records')
    op.drop_table('approval_decisions')
    with op.batch_alter_table('admission_applications', schema=None) as batch_op:
        batch_op.drop_index('ix_admissions_pipeline')

    op.drop_table('admission_applications')
    with op.batch_alter_table('approval_requests', schema=None) as batch_op:
        batch_op.drop_index('ix_approval_inbox')

    op.drop_table('approval_requests')
    with op.batch_alter_table('approval_templates', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_approval_templates_group_id'))

    op.drop_table('approval_templates')

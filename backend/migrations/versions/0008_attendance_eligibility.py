"""Offering attendance policies and eligibility reporting.

Revision ID: 0008
Revises: 0007
"""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attendance_policies",
        sa.Column("offering_id", sa.String(36), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("minimum_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("late_as_present", sa.Boolean(), nullable=False),
        sa.Column("excused_in_total", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["offering_id"], ["course_offerings.id"]),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("minimum_percent BETWEEN 0 AND 100"),
    )
    if op.get_context().dialect.name == "postgresql":
        policy = "EXISTS(SELECT 1 FROM course_offerings o WHERE o.id = attendance_policies.offering_id)"
        op.execute("ALTER TABLE attendance_policies ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE attendance_policies FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_scope ON attendance_policies USING ({policy}) WITH CHECK ({policy})"
        )


def downgrade() -> None:
    op.drop_table("attendance_policies")

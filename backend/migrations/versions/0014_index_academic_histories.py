"""Index academic histories by student.

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_course_registrations_student", "course_registrations", ["student_id", "offering_id"])


def downgrade() -> None:
    op.drop_index("ix_course_registrations_student", table_name="course_registrations")

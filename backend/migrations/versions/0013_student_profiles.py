"""Protected student profiles and contacts.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

PROFILE_TABLES = ("student_profiles", "student_profile_contacts")


def upgrade() -> None:
    op.create_index("uq_students_scope", "student_records", ["id", "group_id", "institution_id"], unique=True)
    op.create_table(
        "student_profiles",
        sa.Column("student_id", sa.String(36), primary_key=True),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("preferred_name", sa.String(160)),
        sa.Column("birth_date", sa.Date()),
        sa.Column("email", sa.String(200)),
        sa.Column("phone", sa.String(32)),
        sa.Column("address", sa.String(400)),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1"),
        sa.UniqueConstraint("student_id", "group_id", "institution_id"),
        sa.ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
    )
    op.create_table(
        "student_profile_contacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("relationship", sa.String(80), nullable=False),
        sa.Column("phone", sa.String(32)),
        sa.Column("email", sa.String(200)),
        sa.Column("address", sa.String(400)),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.CheckConstraint("kind IN ('guardian', 'emergency')"),
        sa.CheckConstraint("phone IS NOT NULL OR (kind = 'guardian' AND email IS NOT NULL)"),
        sa.ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_profiles.student_id", "student_profiles.group_id", "student_profiles.institution_id"],
        ),
    )
    op.create_index("ix_student_contacts", "student_profile_contacts", ["student_id", "kind", "name", "id"])
    op.create_index(
        "uq_student_contact_primary",
        "student_profile_contacts",
        ["student_id", "kind"],
        unique=True,
        sqlite_where=sa.text("is_primary"),
        postgresql_where=sa.text("is_primary"),
    )
    if op.get_context().dialect.name == "postgresql":
        scope = "group_id = current_setting('icms.group_id', true)"
        for table in PROFILE_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({scope}) WITH CHECK ({scope})")


def downgrade() -> None:
    for table in reversed(PROFILE_TABLES):
        op.drop_table(table)
    op.drop_index("uq_students_scope", table_name="student_records")

"""Schema from the original group and organization foundation."""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def identity():
    return sa.Column("id", sa.String(36), primary_key=True)


def name():
    return sa.Column("name", sa.String(200), nullable=False)


def foreign_key(column, parent, nullable=False):
    return sa.Column(column, sa.String(36), sa.ForeignKey(f"{parent}.id"), nullable=nullable)


def upgrade():
    op.create_table("education_groups", identity(), name(), sa.UniqueConstraint("name"))
    op.create_table(
        "institutions", identity(), foreign_key("group_id", "education_groups"), name(),
        sa.UniqueConstraint("group_id", "name"),
    )
    op.create_index("ix_institutions_group_id", "institutions", ["group_id"])
    op.create_table(
        "users", identity(), sa.Column("username", sa.String(120), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(500), nullable=False),
        foreign_key("group_id", "education_groups", nullable=True),
        sa.Column("role", sa.String(30), nullable=False),
    )
    op.create_index("ix_users_group_id", "users", ["group_id"])
    op.create_table(
        "audit_events", identity(), foreign_key("actor", "users"), foreign_key("group_id", "education_groups"),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False),
    )
    op.create_index("ix_audit_events_group_id", "audit_events", ["group_id"])
    for table, column, parent in (
        ("campuses", "institution_id", "institutions"),
        ("departments", "campus_id", "campuses"),
        ("programs", "department_id", "departments"),
    ):
        op.create_table(table, identity(), foreign_key(column, parent), name(), sa.UniqueConstraint(column, "name"))
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    for table in ("programs", "departments", "campuses", "audit_events", "users", "institutions", "education_groups"):
        op.drop_table(table)

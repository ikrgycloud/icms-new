"""Academic calendar and course catalog.

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('academic_regulations',
    sa.Column('program_id', sa.String(length=36), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.ForeignKeyConstraint(['program_id'], ['programs.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('program_id', 'name')
    )
    with op.batch_alter_table('academic_regulations', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_academic_regulations_program_id'), ['program_id'], unique=False)

    op.create_table('courses',
    sa.Column('program_id', sa.String(length=36), nullable=False),
    sa.Column('code', sa.String(length=30), nullable=False),
    sa.Column('credits', sa.Numeric(precision=6, scale=2), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.CheckConstraint('credits >= 0'),
    sa.ForeignKeyConstraint(['program_id'], ['programs.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('program_id', 'code'),
    sa.UniqueConstraint('program_id', 'name')
    )
    with op.batch_alter_table('courses', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_courses_program_id'), ['program_id'], unique=False)

    op.create_table('academic_years',
    sa.Column('regulation_id', sa.String(length=36), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('starts_on', sa.Date(), nullable=False),
    sa.Column('ends_on', sa.Date(), nullable=False),
    sa.CheckConstraint('starts_on <= ends_on'),
    sa.ForeignKeyConstraint(['regulation_id'], ['academic_regulations.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('regulation_id', 'name')
    )
    with op.batch_alter_table('academic_years', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_academic_years_regulation_id'), ['regulation_id'], unique=False)

    op.create_table('academic_semesters',
    sa.Column('academic_year_id', sa.String(length=36), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('starts_on', sa.Date(), nullable=False),
    sa.Column('ends_on', sa.Date(), nullable=False),
    sa.CheckConstraint('starts_on <= ends_on'),
    sa.ForeignKeyConstraint(['academic_year_id'], ['academic_years.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('academic_year_id', 'name')
    )
    with op.batch_alter_table('academic_semesters', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_academic_semesters_academic_year_id'), ['academic_year_id'], unique=False)

    op.create_table('academic_sections',
    sa.Column('semester_id', sa.String(length=36), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.ForeignKeyConstraint(['semester_id'], ['academic_semesters.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('semester_id', 'name')
    )
    with op.batch_alter_table('academic_sections', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_academic_sections_semester_id'), ['semester_id'], unique=False)

    if op.get_context().dialect.name == "postgresql":
        from_program = """
            EXISTS (SELECT 1 FROM programs p
                JOIN departments d ON d.id = p.department_id
                JOIN campuses c ON c.id = d.campus_id
                JOIN institutions i ON i.id = c.institution_id
                WHERE p.id = {table}.program_id AND i.group_id = current_setting('icms.group_id', true))
        """
        policies = {
            "academic_regulations": from_program.format(table="academic_regulations"),
            "courses": from_program.format(table="courses"),
            "academic_years": """
                EXISTS (SELECT 1 FROM academic_regulations r WHERE r.id = academic_years.regulation_id)
            """,
            "academic_semesters": """
                EXISTS (SELECT 1 FROM academic_years y WHERE y.id = academic_semesters.academic_year_id)
            """,
            "academic_sections": """
                EXISTS (SELECT 1 FROM academic_semesters s WHERE s.id = academic_sections.semester_id)
            """,
        }
        for table, policy in policies.items():
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({policy}) WITH CHECK ({policy})")


    with op.batch_alter_table("student_records") as batch:
        batch.add_column(sa.Column("initial_section_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_student_initial_section", "academic_sections", ["initial_section_id"], ["id"])
        batch.create_index("ix_student_records_initial_section_id", ["initial_section_id"])

    matches_institution = """
        SELECT 1 FROM academic_sections s
        JOIN academic_semesters t ON t.id = s.semester_id
        JOIN academic_years y ON y.id = t.academic_year_id
        JOIN academic_regulations r ON r.id = y.regulation_id
        JOIN programs p ON p.id = r.program_id
        JOIN departments d ON d.id = p.department_id
        JOIN campuses c ON c.id = d.campus_id
        JOIN institutions i ON i.id = c.institution_id
        WHERE s.id = NEW.initial_section_id AND i.id = NEW.institution_id AND i.group_id = NEW.group_id
    """
    if op.get_context().dialect.name == "postgresql":
        op.execute(f"""
            CREATE FUNCTION check_icms_initial_section() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NEW.initial_section_id IS NOT NULL AND NOT EXISTS ({matches_institution}) THEN
                    RAISE EXCEPTION 'Section must belong to the student institution' USING ERRCODE = '23503';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER student_initial_section_scope
            BEFORE INSERT OR UPDATE OF initial_section_id, institution_id, group_id ON student_records
            FOR EACH ROW EXECUTE FUNCTION check_icms_initial_section()
        """)
    else:
        for event, clause in (
            ("insert", "INSERT"), ("update", "UPDATE OF initial_section_id, institution_id, group_id"),
        ):
            op.execute(f"""
                CREATE TRIGGER student_initial_section_scope_{event}
                BEFORE {clause} ON student_records
                WHEN NEW.initial_section_id IS NOT NULL AND NOT EXISTS ({matches_institution})
                BEGIN SELECT RAISE(ABORT, 'Section must belong to the student institution'); END
            """)


def downgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP TRIGGER student_initial_section_scope ON student_records")
        op.execute("DROP FUNCTION check_icms_initial_section()")
    else:
        op.execute("DROP TRIGGER student_initial_section_scope_insert")
        op.execute("DROP TRIGGER student_initial_section_scope_update")
    with op.batch_alter_table("student_records") as batch:
        batch.drop_index("ix_student_records_initial_section_id")
        batch.drop_constraint("fk_student_initial_section", type_="foreignkey")
        batch.drop_column("initial_section_id")

    with op.batch_alter_table('academic_sections', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_academic_sections_semester_id'))

    op.drop_table('academic_sections')
    with op.batch_alter_table('academic_semesters', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_academic_semesters_academic_year_id'))

    op.drop_table('academic_semesters')
    with op.batch_alter_table('academic_years', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_academic_years_regulation_id'))

    op.drop_table('academic_years')
    with op.batch_alter_table('courses', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_courses_program_id'))

    op.drop_table('courses')
    with op.batch_alter_table('academic_regulations', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_academic_regulations_program_id'))

    op.drop_table('academic_regulations')

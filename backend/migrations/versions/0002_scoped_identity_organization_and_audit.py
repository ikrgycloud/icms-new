"""Scoped identity, organization and audit.

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('login_budgets',
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('window', sa.Integer(), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_table('access_roles',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('permissions', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['group_id'], ['education_groups.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('group_id', 'name'),
    sa.UniqueConstraint('id', 'group_id')
    )
    with op.batch_alter_table('access_roles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_access_roles_group_id'), ['group_id'], unique=False)

    op.create_table('audit_heads',
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('sequence', sa.Integer(), nullable=False),
    sa.Column('digest', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['group_id'], ['education_groups.id'], ),
    sa.PrimaryKeyConstraint('group_id')
    )
    op.create_table('login_sessions',
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash')
    )
    with op.batch_alter_table('login_sessions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_login_sessions_expires_at'), ['expires_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_login_sessions_user_id'), ['user_id'], unique=False)

    op.create_table('schools',
    sa.Column('campus_id', sa.String(length=36), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.ForeignKeyConstraint(['campus_id'], ['campuses.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('campus_id', 'name'),
    sa.UniqueConstraint('id', 'campus_id')
    )
    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_schools_campus_id'), ['campus_id'], unique=False)

    with op.batch_alter_table('campuses', schema=None) as batch_op:
        batch_op.add_column(sa.Column('city', sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False))
        batch_op.add_column(sa.Column('version', sa.Integer(), server_default='1', nullable=False))

    with op.batch_alter_table('departments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('school_id', sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False))
        batch_op.add_column(sa.Column('version', sa.Integer(), server_default='1', nullable=False))
        batch_op.create_foreign_key('fk_department_school', 'schools', ['school_id', 'campus_id'], ['id', 'campus_id'])

    with op.batch_alter_table('education_groups', schema=None) as batch_op:
        batch_op.add_column(sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False))
        batch_op.add_column(sa.Column('version', sa.Integer(), server_default='1', nullable=False))

    with op.batch_alter_table('institutions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('category', sa.String(length=60), nullable=True))
        batch_op.add_column(sa.Column('city', sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False))
        batch_op.add_column(sa.Column('version', sa.Integer(), server_default='1', nullable=False))
        batch_op.create_unique_constraint('uq_institutions_tenant', ['id', 'group_id'])

    with op.batch_alter_table('programs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False))
        batch_op.add_column(sa.Column('version', sa.Integer(), server_default='1', nullable=False))

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False))
        batch_op.add_column(sa.Column('oidc_subject', sa.String(length=255), nullable=True))
        batch_op.create_unique_constraint('uq_users_oidc_subject', ['oidc_subject'])
        batch_op.create_unique_constraint('uq_users_tenant', ['id', 'group_id'])

    op.create_table('access_grants',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('role_id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('scope_kind', sa.String(length=20), nullable=False),
    sa.Column('scope_id', sa.String(length=36), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("scope_kind IN ('group', 'institution', 'campus', 'department')"),
    sa.CheckConstraint('ends_at IS NULL OR ends_at > starts_at'),
    sa.ForeignKeyConstraint(['group_id'], ['education_groups.id'], ),
    sa.ForeignKeyConstraint(['role_id', 'group_id'], ['access_roles.id', 'access_roles.group_id'], ),
    sa.ForeignKeyConstraint(['user_id', 'group_id'], ['users.id', 'users.group_id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('access_grants', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_access_grants_group_id'), ['group_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_access_grants_role_id'), ['role_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_access_grants_user_id'), ['user_id'], unique=False)

    op.create_table('audit_entries',
    sa.Column('group_id', sa.String(length=36), nullable=False),
    sa.Column('sequence', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('institution_id', sa.String(length=36), nullable=True),
    sa.Column('actor_id', sa.String(length=36), nullable=False),
    sa.Column('role', sa.String(length=120), nullable=False),
    sa.Column('action', sa.String(length=100), nullable=False),
    sa.Column('entity_id', sa.String(length=36), nullable=False),
    sa.Column('request_id', sa.String(length=36), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('data', sa.JSON(), nullable=False),
    sa.Column('previous_digest', sa.String(length=64), nullable=False),
    sa.Column('digest', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['education_groups.id'], ),
    sa.ForeignKeyConstraint(['institution_id', 'group_id'], ['institutions.id', 'institutions.group_id']),
    sa.PrimaryKeyConstraint('group_id', 'sequence')
    )
    if op.get_context().dialect.name == "postgresql":
        for table in ("access_roles", "access_grants", "audit_heads", "audit_entries"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            scope = "group_id = current_setting('icms.group_id', true)"
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({scope}) WITH CHECK ({scope})")
        op.execute("""
            CREATE FUNCTION reject_icms_audit_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'Audit entries are append-only'; END
            $$
        """)
        op.execute("""
            CREATE TRIGGER audit_entries_append_only BEFORE UPDATE OR DELETE ON audit_entries
            FOR EACH ROW EXECUTE FUNCTION reject_icms_audit_mutation()
        """)
    else:
        for verb in ("UPDATE", "DELETE"):
            op.execute(f"""
                CREATE TRIGGER audit_entries_no_{verb.lower()} BEFORE {verb} ON audit_entries
                BEGIN SELECT RAISE(ABORT, 'Audit entries are append-only'); END
            """)



def downgrade() -> None:
    op.drop_table('audit_entries')
    with op.batch_alter_table('access_grants', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_access_grants_user_id'))
        batch_op.drop_index(batch_op.f('ix_access_grants_role_id'))
        batch_op.drop_index(batch_op.f('ix_access_grants_group_id'))

    op.drop_table('access_grants')
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP FUNCTION reject_icms_audit_mutation()")
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_constraint('uq_users_tenant', type_='unique')
        batch_op.drop_constraint('uq_users_oidc_subject', type_='unique')
        batch_op.drop_column('oidc_subject')
        batch_op.drop_column('active')

    with op.batch_alter_table('programs', schema=None) as batch_op:
        batch_op.drop_column('version')
        batch_op.drop_column('active')

    with op.batch_alter_table('institutions', schema=None) as batch_op:
        batch_op.drop_constraint('uq_institutions_tenant', type_='unique')
        batch_op.drop_column('version')
        batch_op.drop_column('active')
        batch_op.drop_column('city')
        batch_op.drop_column('category')

    with op.batch_alter_table('education_groups', schema=None) as batch_op:
        batch_op.drop_column('version')
        batch_op.drop_column('active')

    with op.batch_alter_table('departments', schema=None) as batch_op:
        batch_op.drop_constraint('fk_department_school', type_='foreignkey')
        batch_op.drop_column('version')
        batch_op.drop_column('active')
        batch_op.drop_column('school_id')

    with op.batch_alter_table('campuses', schema=None) as batch_op:
        batch_op.drop_column('version')
        batch_op.drop_column('active')
        batch_op.drop_column('city')

    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_schools_campus_id'))

    op.drop_table('schools')
    with op.batch_alter_table('login_sessions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_login_sessions_user_id'))
        batch_op.drop_index(batch_op.f('ix_login_sessions_expires_at'))

    op.drop_table('login_sessions')
    op.drop_table('audit_heads')
    with op.batch_alter_table('access_roles', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_access_roles_group_id'))

    op.drop_table('access_roles')
    op.drop_table('login_budgets')

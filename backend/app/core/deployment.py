from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parents[3]


class DeploymentError(RuntimeError):
    pass


def alembic_config() -> Config:
    return Config(str(ROOT / "alembic.ini"))


def check_database(engine, *, deployed: bool = False) -> None:
    expected = set(ScriptDirectory.from_config(alembic_config()).get_heads())
    try:
        with engine.connect() as connection:
            current = set(MigrationContext.configure(connection).get_current_heads())
            if current != expected:
                raise DeploymentError("Database migrations do not match this application release")
            if deployed:
                role_is_restricted = connection.scalar(
                    text("""
                    SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)
                        AND NOT has_schema_privilege(current_schema(), 'CREATE')
                        AND NOT pg_has_role(c.relowner, 'MEMBER')
                    FROM pg_roles, pg_class AS c
                    WHERE rolname = current_user AND c.oid = to_regclass('alembic_version')
                """)
                )
                if not role_is_restricted:
                    raise DeploymentError("The application must connect using the restricted PostgreSQL role")
    except SQLAlchemyError:
        raise DeploymentError("Database readiness check failed") from None

import argparse
import sys
from getpass import getpass

from alembic import command
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.database import make_engine, uid
from backend.app.core.deployment import DeploymentError, alembic_config, check_database
from backend.app.directory.models import Group
from backend.app.identity.models import User
from backend.app.identity.session import DUMMY_HASH, ph

# The standalone CLI needs the parent model loaded before flushing a User.
assert Group.metadata is User.metadata

LEGACY_COLUMNS = {
    "education_groups": {"id", "name"},
    "institutions": {"id", "group_id", "name"},
    "users": {"id", "username", "password_hash", "group_id", "role"},
    "audit_events": {"id", "actor", "group_id", "action", "entity_id"},
    "campuses": {"id", "institution_id", "name"},
    "departments": {"id", "campus_id", "name"},
    "programs": {"id", "department_id", "name"},
}


def require_migrations(engine, *, deployed: bool = False) -> None:
    try:
        check_database(engine, deployed=deployed)
    except DeploymentError as exc:
        raise SystemExit(str(exc)) from None


def adopt_legacy(engine) -> None:
    inspector = inspect(engine)
    if set(inspector.get_table_names()) != set(LEGACY_COLUMNS) or any(
        {column["name"] for column in inspector.get_columns(table)} != fields
        or inspector.get_pk_constraint(table)["constrained_columns"] != ["id"]
        for table, fields in LEGACY_COLUMNS.items()
    ):
        raise SystemExit("Database does not match the original, unversioned ICMS schema.")
    command.stamp(alembic_config(), "0001")
    print("Recorded the original schema revision. Run alembic upgrade head to apply upgrades.")


def bootstrap(engine, settings: Settings, subject: str | None, password_stdin: bool) -> None:
    require_migrations(engine, deployed=settings.deployed)
    with Session(engine) as session:
        if session.scalar(select(User.id).where(User.role == "platform_admin").limit(1)):
            raise SystemExit("Platform administrator already exists.")
        if settings.auth_mode == "oidc":
            if not subject or len(subject) > 255 or password_stdin:
                raise SystemExit("Supply the provisioned identity provider subject with --oidc-subject.")
            password_hash = DUMMY_HASH
        else:
            if subject:
                raise SystemExit("--oidc-subject requires OIDC mode.")
            password = (
                sys.stdin.readline().rstrip("\r\n")
                if password_stdin
                else getpass("Platform admin password (15 to 128 characters): ")
            )
            if not 15 <= len(password) <= 128:
                raise SystemExit("Invalid password length.")
            password_hash = ph.hash(password)
        session.add(
            User(
                id=uid(),
                username="platform-admin",
                password_hash=password_hash,
                role="platform_admin",
                oidc_subject=subject,
            )
        )
        session.commit()
    print("Platform administrator created.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ICMS administration")
    commands = parser.add_subparsers(dest="command", required=True)
    initial = commands.add_parser("bootstrap", help="Create the first platform administrator")
    initial.add_argument("--oidc-subject")
    initial.add_argument("--password-stdin", action="store_true")
    commands.add_parser("preflight", help="Check the database revision and deployment credentials")
    commands.add_parser("adopt-legacy", help="Record the revision of an original, unversioned database")
    args = parser.parse_args(argv)
    settings = Settings.load()
    engine = make_engine(settings.database_url)
    try:
        if args.command == "bootstrap":
            bootstrap(engine, settings, args.oidc_subject, args.password_stdin)
        elif args.command == "preflight":
            require_migrations(engine, deployed=settings.deployed)
            print("Database revision and runtime role passed preflight.")
        else:
            adopt_legacy(engine)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

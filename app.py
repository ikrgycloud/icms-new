"""Local compatibility entry point for existing organization API clients."""

from backend.app.audit.models import LegacyAudit as Audit
from backend.app.core.database import Base as Base
from backend.app.core.database import uid as uid
from backend.app.directory.models import Group as Group
from backend.app.directory.models import Institution as Institution
from backend.app.directory.schemas import NameInput as NameInput
from backend.app.identity.models import User as User
from backend.app.identity.session import ph as ph
from backend.app.main import make_app as build_app

__all__ = ["app", "make_app", "Audit", "Base", "Group", "Institution", "NameInput", "User", "ph", "uid"]


def make_app(database_url=None):
    return build_app(database_url, legacy=True)


app = make_app()

"""Create the local platform administrator after running Alembic migrations."""

import sys

from backend.app.cli import main

if __name__ == "__main__":
    main(["bootstrap", *sys.argv[1:]])

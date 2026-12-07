"""initial schema"""

from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parent.parent / "sql"


def _run(name: str) -> None:
    for statement in (SQL / name).read_text(encoding="utf-8").split(";"):
        if statement.strip():
            op.execute(statement)


def upgrade() -> None:
    _run("0001_initial_up.sql")


def downgrade() -> None:
    _run("0001_initial_down.sql")

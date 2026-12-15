"""baseline: an empty schema at a known revision

Revision ID: 0001
Revises:
Create Date: 2026-12-15 04:00:00+00:00

No tables yet: P00 only needs `alembic_version` to exist, so `/health/ready` can compare the
database with the code head and the `migrate` job has something real to run. The tables arrive
with P06 (DB-01).
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Nothing to create: this revision only marks the baseline."""


def downgrade() -> None:
    """Nothing to drop."""

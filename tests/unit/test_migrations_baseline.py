"""The Alembic baseline as code: one head, a naming convention for every constraint kind."""

from __future__ import annotations

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Column, Integer, MetaData, Table, UniqueConstraint
from sqlalchemy.schema import CreateTable
from tests.db_support import BACKEND_DIR

from srs.adapters.db.base import NAMING_CONVENTION, metadata
from srs.adapters.db.readiness import code_head_revision

ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


def test_the_baseline_is_the_single_head_revision() -> None:
    assert code_head_revision(ALEMBIC_INI) == "0001"
    script = ScriptDirectory.from_config(Config(str(ALEMBIC_INI)))
    assert script.get_heads() == ["0001"]
    assert script.get_revision("0001").down_revision is None


def test_the_metadata_names_every_kind_of_constraint() -> None:
    assert set(NAMING_CONVENTION) == {"ix", "uq", "ck", "fk", "pk"}
    assert metadata.naming_convention == NAMING_CONVENTION


def test_a_primary_key_and_a_unique_constraint_get_deterministic_names() -> None:
    table = Table(
        "sample",
        MetaData(naming_convention=NAMING_CONVENTION),
        Column("id", Integer, primary_key=True),
        Column("code", Integer),
        UniqueConstraint("code"),
    )
    ddl = str(CreateTable(table))
    assert "CONSTRAINT pk_sample PRIMARY KEY (id)" in ddl
    assert "CONSTRAINT uq_sample_code UNIQUE (code)" in ddl

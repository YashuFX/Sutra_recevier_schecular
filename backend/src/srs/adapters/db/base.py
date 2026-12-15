"""The SQLAlchemy `MetaData` of the schema, with the constraint naming convention.

Every index and constraint gets a deterministic name, so Alembic can drop and compare them on
MySQL, where an unnamed constraint gets a server-chosen name. The tables arrive with P06; this
module only fixes the convention they all use (ADR 0001).
"""

from __future__ import annotations

from sqlalchemy import MetaData

# The convention from the SQLAlchemy / Alembic documentation ("Configuring Constraint Naming
# Conventions"); MySQL limits identifiers to 64 characters, so names stay short.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)

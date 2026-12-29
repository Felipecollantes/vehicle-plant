"""Alembic runs this file to connect to the database and apply the migrations."""

import os
from functools import partial

import psycopg
from alembic import context
from sqlalchemy import create_engine

address = os.environ.get("MIGRATION_DATABASE_URL")
if not address:
    raise SystemExit("MIGRATION_DATABASE_URL is missing: see README.md")

engine = create_engine(
    "postgresql+psycopg://", creator=partial(psycopg.connect, address)
)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()

"""A new database for each test, deleted at the end, and the API that uses it."""

import os
from collections.abc import Iterator
from contextlib import closing
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from plant.api import app

type Connection = psycopg.Connection[tuple[object, ...]]

ADMINISTRATOR = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"
)


def connect(address: str) -> Connection:
    return psycopg.connect(address, autocommit=True)


@pytest.fixture
def empty_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    name = f"test_plant_{uuid4().hex}"
    address = make_conninfo(ADMINISTRATOR, dbname=name)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", address)
    with closing(connect(ADMINISTRATOR)) as administrator:
        administrator.execute(
            sql.SQL("create database {}").format(sql.Identifier(name))
        )
        try:
            yield address
        finally:
            administrator.execute(
                sql.SQL("drop database {} with (force)").format(sql.Identifier(name))
            )


@pytest.fixture
def database(empty_database: str) -> str:
    command.upgrade(Config("alembic.ini"), "head")
    return empty_database


@pytest.fixture
def owner(database: str) -> Iterator[Connection]:
    with closing(connect(database)) as connection:
        yield connection


@pytest.fixture
def client(database: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # It acts as `app` without knowing its password.
    address = make_conninfo(database, options="-c role=app")
    monkeypatch.setenv("DATABASE_URL", address)
    with TestClient(app) as client:
        yield client

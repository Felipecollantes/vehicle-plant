"""Lend each request a connection, inside one transaction."""

from collections.abc import Iterator
from typing import Annotated

import psycopg
from fastapi import Depends, Request
from psycopg_pool import ConnectionPool

type Connection = psycopg.Connection[tuple[object, ...]]
type Pool = ConnectionPool[Connection]

SECONDS_FOR_A_CONNECTION = 2
SECONDS_PER_QUERY = 5


def limit_time(connection: Connection) -> None:
    connection.execute(
        "select set_config('statement_timeout', %s, false)", (f"{SECONDS_PER_QUERY}s",)
    )


def create_pool(address: str) -> Pool:
    return ConnectionPool(
        address,
        min_size=1,
        max_size=10,
        timeout=SECONDS_FOR_A_CONNECTION,
        kwargs={"autocommit": True},
        configure=limit_time,
        # A connection that died while waiting is replaced before lending it.
        check=ConnectionPool.check_connection,
        open=False,
    )


def begin(request: Request) -> Iterator[Connection]:
    with request.app.state.pool.connection() as connection, connection.transaction():
        yield connection


# "function": it is saved before answering, so nobody hears a yes that is not true.
Database = Annotated[Connection, Depends(begin, scope="function")]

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
# Later than this it stops waiting longer each time, and every request tries again.
SECONDS_RECONNECTING = 5
# When the server disappears without closing: notice it in about 10 seconds.
SILENT_CUT = {
    "connect_timeout": 5,
    "keepalives_idle": 4,
    "keepalives_interval": 2,
    "keepalives_count": 3,
    "tcp_user_timeout": 10_000,
}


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
        reconnect_timeout=SECONDS_RECONNECTING,
        kwargs={"autocommit": True, **SILENT_CUT},
        configure=limit_time,
        # A connection that died while waiting is replaced before lending it.
        check=ConnectionPool.check_connection,
        open=False,
    )


def begin(request: Request) -> Iterator[Connection]:
    with request.app.state.pool.connection() as connection, connection.transaction():
        yield connection
        if request.state.given_up:
            # The person already has an answer: undo the change, without another error.
            raise psycopg.Rollback


# "function": it is saved before answering, so nobody hears a yes that is not true.
Database = Annotated[Connection, Depends(begin, scope="function")]

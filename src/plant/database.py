"""Lend each request a connection, inside one transaction."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from typing import Annotated

import psycopg
from fastapi import Depends, Request
from psycopg_pool import ConnectionPool, TooManyRequests

type Connection = psycopg.Connection[tuple[object, ...]]
type Pool = ConnectionPool[Connection]

# Also the requests that use the database at once: the rest wait for their turn. If they
# waited in the pool they would take the 40 threads of the server, and those who already
# have a connection need one to finish.
CONNECTIONS = 10
SECONDS_FOR_A_TURN = 5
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


def turn_off_jit(connection: Connection) -> None:
    # Every query of the API is short: compiling one (JIT) never pays off.
    connection.execute("set jit = off")


def prepare(connection: Connection) -> None:
    turn_off_jit(connection)
    connection.execute(
        "select set_config('statement_timeout', %s, false)", (f"{SECONDS_PER_QUERY}s",)
    )


def create_pool(address: str) -> Pool:
    return ConnectionPool(
        address,
        min_size=1,
        max_size=CONNECTIONS,
        timeout=SECONDS_FOR_A_CONNECTION,
        reconnect_timeout=SECONDS_RECONNECTING,
        kwargs={"autocommit": True, **SILENT_CUT},
        configure=prepare,
        # A connection that died while waiting is replaced before lending it.
        check=ConnectionPool.check_connection,
        open=False,
    )


async def wait_for_turn(request: Request) -> AsyncIterator[None]:
    """Wait without a thread, and after the body: a slow sender takes no turn."""
    turns = request.app.state.turns
    try:
        async with asyncio.timeout(SECONDS_FOR_A_TURN):
            await turns.acquire()
    except TimeoutError as error:
        raise TooManyRequests(f"no turn in {SECONDS_FOR_A_TURN} seconds") from error
    try:
        yield
    finally:
        turns.release()


Turn = Annotated[None, Depends(wait_for_turn, scope="function")]


def begin(request: Request, _turn: Turn) -> Iterator[Connection]:
    with request.app.state.pool.connection() as connection, connection.transaction():
        yield connection
        if request.state.given_up:
            # The person already has an answer: undo the change, without another error.
            raise psycopg.Rollback


# "function": it is saved before answering, so nobody hears a yes that is not true.
Database = Annotated[Connection, Depends(begin, scope="function")]

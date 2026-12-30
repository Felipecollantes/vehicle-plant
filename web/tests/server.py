"""The real application for the browser tests, with a database of its own.

`plant.ts` starts one for each worker. It prints its address, and when its input closes
it stops and deletes the database: that happens even if the tests are killed.
"""

import logging
import os
import signal
import socket
import sys
import threading
from contextlib import closing
from uuid import uuid4

import psycopg
import uvicorn
from alembic import command
from alembic.config import Config
from psycopg import sql
from psycopg.conninfo import make_conninfo

# The same one as in tests/conftest.py.
ADMINISTRATOR = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"
)


def serve() -> None:
    server = uvicorn.Server(
        uvicorn.Config("plant.api:app", access_log=False, log_config=None)
    )

    def stop_when_the_input_closes() -> None:
        sys.stdin.read()
        server.should_exit = True

    # Any free port: several workers and several folders can test at once.
    with socket.create_server(("127.0.0.1", 0)) as listener:
        # asyncio does not do it for a socket made here, and each answer took 40 ms more.
        listener.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=stop_when_the_input_closes, daemon=True).start()
        sys.stdout.write(f"http://127.0.0.1:{listener.getsockname()[1]}\n")
        sys.stdout.flush()
        server.run(sockets=[listener])


def main() -> None:
    # One line for each request would hide the test that fails.
    logging.basicConfig(level=logging.ERROR)
    # Only its input stops it: a signal would end it without deleting the database.
    for each in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(each, signal.SIG_IGN)
    name = f"test_plant_{uuid4().hex}"
    address = make_conninfo(ADMINISTRATOR, dbname=name)
    with closing(psycopg.connect(ADMINISTRATOR, autocommit=True)) as administrator:
        administrator.execute(
            sql.SQL("create database {}").format(sql.Identifier(name))
        )
        try:
            os.environ["MIGRATION_DATABASE_URL"] = address
            # One at a time: all the databases share the user that they create.
            administrator.execute("select pg_advisory_lock(1)")
            command.upgrade(Config("alembic.ini"), "head")
            administrator.execute("select pg_advisory_unlock(1)")
            # It acts as `app` without knowing its password.
            os.environ["DATABASE_URL"] = make_conninfo(address, options="-c role=app")
            serve()
        finally:
            administrator.execute(
                sql.SQL("drop database {} with (force)").format(sql.Identifier(name))
            )


if __name__ == "__main__":
    main()

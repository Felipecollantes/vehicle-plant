"""Prove that the API is timed with the right vehicles, and against the right server."""

import os
import runpy
import subprocess
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from conftest import Connection
from fastapi.testclient import TestClient

SCRIPT = "performance/api.py"


@pytest.fixture
def plant(owner: Connection) -> Connection:
    runpy.run_path("performance/load.py")["load"](owner, 20_000)
    return owner


@pytest.mark.parametrize("name", ["Its steps", "Its defects"])
def test_each_list_is_timed_with_vehicles_that_have_it(
    plant: Connection, client: TestClient, name: str
) -> None:
    address, query = runpy.run_path(SCRIPT)["READINGS"][name]
    vehicles = [row[0] for row in plant.execute(query)]
    assert vehicles
    for vehicle in vehicles[:: len(vehicles) // 50 + 1]:
        answer = client.get(address.format(vehicle=vehicle)).json()
        assert answer if name == "Its steps" else answer["items"]


class OtherServer(BaseHTTPRequestHandler):
    """The server of another database: it has these vehicles, with other numbers."""

    received: list[str]

    def do_GET(self) -> None:
        self.answer("GET")

    def do_POST(self) -> None:
        self.answer("POST")

    def answer(self, method: str) -> None:
        self.received.append(method)
        body = b'{"number": "other"}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        """Do not write each request among the results of the tests."""


@pytest.fixture
def other_server() -> Iterator[str]:
    OtherServer.received = []
    with ThreadingHTTPServer(("localhost", 0), OtherServer) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        yield f"localhost:{server.server_port}"
        server.shutdown()


@pytest.mark.usefixtures("plant")
def test_it_creates_nothing_in_the_server_of_another_database(
    database: str, other_server: str
) -> None:
    result = subprocess.run(
        [".venv/bin/python", "performance/api.py"],
        env=os.environ
        | {"PERFORMANCE_DATABASE_URL": database, "PERFORMANCE_API": other_server},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "uses another database" in result.stderr
    assert OtherServer.received == ["GET"]

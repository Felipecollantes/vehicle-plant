"""Prove what the log says when the browser cuts a request."""

import asyncio
import json
import logging
import runpy
import socket
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Thread

import pytest
import uvicorn
from conftest import Connection, connect
from fastapi.testclient import TestClient
from starlette.responses import FileResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from plant import logs
from plant.api import app

VEHICLE = b'{"number": "V-001", "model": "M1", "manual_version": "1.0"}'
BODY = {"type": "http.request", "body": VEHICLE, "more_body": False}
HALF_A_BODY = {"type": "http.request", "body": VEHICLE[:10], "more_body": True}


@pytest.fixture(autouse=True)
def note_everything(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)


@pytest.fixture
def web(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ASGIApp:
    """Return an API that serves a built web: cutting one of its files is the case."""
    module = Path("src/plant/api.py").resolve()
    (tmp_path / "web/dist").mkdir(parents=True)
    (tmp_path / "web/dist/index.html").write_text("<p>Plant</p>")
    monkeypatch.chdir(tmp_path)
    return runpy.run_path(str(module))["app"]


def request(method: str, path: str) -> Scope:
    return {
        "type": "http",
        # The version that uvicorn declares: with it, a file is watched for a cut.
        "asgi": {"spec_version": "2.3"},
        "method": method,
        "path": path,
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
    }


def browser_that_leaves(*sent: Message) -> Receive:
    """Give what the browser sent and then, always, that it has left."""
    pending = list(sent)

    async def receive() -> Message:
        return pending.pop(0) if pending else {"type": "http.disconnect"}

    return receive


async def ignore(_: Message) -> None:
    pass


def leave(client: TestClient, method: str, path: str, *sent: Message) -> None:
    assert client.portal is not None
    send: Send = ignore
    client.portal.call(app, request(method, path), browser_that_leaves(*sent), send)


@pytest.fixture
def server() -> Iterator[tuple[str, int]]:
    """Run a real server: the test client never asks for the permission to send."""
    config = uvicorn.Config(app, lifespan="off", log_config=None)
    running = uvicorn.Server(config)
    # Already listening: who connects before the server is ready just waits.
    with socket.create_server(("127.0.0.1", 0)) as listening:
        thread = Thread(target=running.run, args=([listening],))
        thread.start()
        try:
            yield listening.getsockname()
        finally:
            running.should_exit = True
            thread.join()


@pytest.mark.parametrize(
    ("method", "path", "answer"),
    [
        ("POST", "/api/vehicles", b"HTTP/1.1 413 "),
        ("POST", "/api/nothing", b"HTTP/1.1 404 "),
        ("DELETE", "/api/vehicles", b"HTTP/1.1 405 "),
    ],
)
def test_a_rejected_body_is_not_asked_for(
    server: tuple[str, int], method: str, path: str, answer: bytes
) -> None:
    headers = (
        f"{method} {path} HTTP/1.1\r\nHost: plant\r\nContent-Type: application/json\r\n"
        "Content-Length: 2000000\r\nExpect: 100-continue\r\n\r\n"
    )
    with socket.create_connection(server, timeout=5) as browser:
        browser.sendall(headers.encode())
        with browser.makefile("rb") as received:
            assert received.readline().startswith(answer)


def test_a_cut_is_known_after_the_permission_to_send_was_given(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    scope = request("POST", "/api/vehicles")
    scope["headers"].append((b"expect", b"100-continue"))
    assert client.portal is not None
    client.portal.call(app, scope, browser_that_leaves(BODY), ignore)
    assert request_line(caplog)["status"] is None


def lines(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    formatter = logs.JsonFormatter()
    ours = [each for each in caplog.records if each.name.startswith("plant.")]
    return [json.loads(formatter.format(each)) for each in ours]


def request_line(caplog: pytest.LogCaptureFixture) -> dict[str, object]:
    (line,) = [each for each in lines(caplog) if each["message"] == "request"]
    return line


def test_a_cut_is_not_an_error(web: ASGIApp, caplog: pytest.LogCaptureFixture) -> None:
    asyncio.run(web(request("GET", "/"), browser_that_leaves(), ignore))
    assert [each for each in lines(caplog) if each["level"] == "ERROR"] == []
    assert [each["message"] for each in lines(caplog)] == ["request"]


def test_a_cut_file_leaves_its_line_without_a_status(
    web: ASGIApp, caplog: pytest.LogCaptureFixture
) -> None:
    asyncio.run(web(request("GET", "/"), browser_that_leaves(), ignore))
    line = request_line(caplog)
    assert (line["method"], line["path"], line["status"]) == ("GET", "/", None)
    assert len(str(line["request_id"])) == 32
    assert isinstance(line["milliseconds"], float)


@pytest.mark.parametrize(
    ("method", "sent"),
    [("GET", ()), ("POST", (BODY,)), ("POST", (HALF_A_BODY,))],
    ids=["reading", "writing", "in the middle of the body"],
)
def test_a_cut_call_to_the_api_claims_no_status(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
    method: str,
    sent: tuple[Message, ...],
) -> None:
    leave(client, method, "/api/vehicles", *sent)
    line = request_line(caplog)
    assert (line["method"], line["path"]) == (method, "/api/vehicles")
    assert line["status"] is None
    # Nothing that arrived was wrong, also when the body did not arrive whole.
    assert line["error"] is None
    assert [each for each in lines(caplog) if each["level"] == "ERROR"] == []


def test_a_whole_body_that_is_wrong_is_noted_also_if_the_browser_left(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    unreadable = {"type": "http.request", "body": b"\xff", "more_body": False}
    leave(client, "POST", "/api/vehicles", unreadable)
    line = request_line(caplog)
    assert (line["status"], line["error"]) == (None, "malformed_request")


def test_a_real_error_is_noted_while_the_browser_waits(
    client: TestClient, owner: Connection, caplog: pytest.LogCaptureFixture
) -> None:
    owner.execute("revoke insert on audit_log from app")
    headers = {"Content-Type": "application/json"}
    answer = client.post("/api/vehicles", content=VEHICLE, headers=headers)
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    cause, line = lines(caplog)
    assert (cause["level"], cause["message"]) == ("ERROR", "unexpected error")
    assert "permission denied for table audit_log" in str(cause["cause"])
    assert cause["request_id"] == line["request_id"]
    assert line["status"] == 500


def test_a_real_error_is_noted_also_if_the_browser_left(
    client: TestClient, owner: Connection, caplog: pytest.LogCaptureFixture
) -> None:
    owner.execute("revoke insert on audit_log from app")
    leave(client, "POST", "/api/vehicles", BODY)
    cause, line = lines(caplog)
    assert (cause["level"], cause["message"]) == ("ERROR", "unexpected error")
    assert "permission denied for table audit_log" in str(cause["cause"])
    assert cause["request_id"] == line["request_id"]
    assert (line["status"], line["error"]) == (None, "internal_error")


def test_a_cut_is_not_known_by_the_text_of_an_error(
    web: ASGIApp,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def fail(_: FileResponse, scope: Scope, receive: Receive, send: Send) -> None:
        assert (await receive())["type"] == "http.disconnect"
        raise RuntimeError("No response returned.")

    monkeypatch.setattr(FileResponse, "__call__", fail)
    asyncio.run(web(request("GET", "/"), browser_that_leaves(), ignore))
    cause, _ = lines(caplog)
    assert (cause["level"], cause["message"]) == ("ERROR", "unexpected error")
    assert str(cause["cause"]).startswith("RuntimeError: ")
    assert "in fail" in str(cause["cause"])


def test_what_a_cut_request_changed_is_still_saved(
    client: TestClient, owner: Connection
) -> None:
    leave(client, "POST", "/api/vehicles", BODY)
    assert owner.execute("select count(*) from vehicle").fetchone() == (1,)


def test_a_cut_request_over_its_time_saves_nothing(
    client: TestClient,
    database: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(logs, "SECONDS_PER_REQUEST", 0.3)
    with ThreadPoolExecutor(1) as person, closing(connect(database)) as other:
        with other.transaction():
            other.execute("lock table vehicle")
            waiting = person.submit(leave, client, "POST", "/api/vehicles", BODY)
            time.sleep(1)
        waiting.result()
        assert other.execute("select count(*) from vehicle").fetchone() == (0,)
    line = request_line(caplog)
    assert (line["status"], line["error"]) == (None, "service_unavailable")

"""Prove the API with a real PostgreSQL and the permissions of `app`."""

import asyncio
import json
import logging
import re
import runpy
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier, Semaphore

import pytest
from conftest import ADMINISTRATOR, Connection, connect
from fastapi.testclient import TestClient
from httpx2 import Response as Answer
from psycopg import errors as database_errors
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from starlette.types import Message

import plant.database
from plant import errors, logs
from plant.api import MAX_BODY_BYTES, app
from plant.database import CONNECTIONS
from plant.vehicles import LAST_ID

NEW = {"number": "V-001", "model": "M1", "manual_version": "1.0"}
ID = re.compile(r"[0-9a-f]{32}")


def problem(answer: Answer, code: str) -> errors.Problem:
    """Check the shape that every error shares, and return it."""
    assert answer.headers["content-type"] == errors.MEDIA_TYPE
    found = errors.Problem.model_validate(answer.json(), extra="forbid")
    assert (found.code, found.status) == (code, answer.status_code)
    assert found.status == errors.ERRORS[code].status
    assert found.type == f"{errors.ADDRESS}#{code}"
    assert found.request_id == answer.headers["x-request-id"]
    assert ID.fullmatch(found.request_id)
    return found


def lines(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    formatter = logs.JsonFormatter()
    ours = [each for each in caplog.records if each.name.startswith("plant.")]
    return [json.loads(formatter.format(each)) for each in ours]


def test_the_api_works_without_having_built_the_web(
    database: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", database)
    module = Path("src/plant/api.py").resolve()
    monkeypatch.chdir(tmp_path)
    alone = runpy.run_path(str(module))["app"]
    with TestClient(alone) as client:
        assert client.get("/api/vehicles").json()["items"] == []
        problem(client.get("/", headers={"Accept": "text/html"}), "not_found")


def test_only_a_long_answer_travels_compressed(client: TestClient) -> None:
    for number in range(10):
        client.post("/api/vehicles", json=NEW | {"number": f"V-{number}"})
    compressed = {"Accept-Encoding": "gzip"}
    long = client.get("/api/vehicles", headers=compressed)
    assert long.headers["content-encoding"] == "gzip"
    assert len(long.json()["items"]) == 10
    short = client.get("/api/vehicles/1", headers=compressed)
    assert "content-encoding" not in short.headers


def test_a_new_vehicle_is_planned_and_noted(
    client: TestClient, owner: Connection
) -> None:
    answer = client.post("/api/vehicles", json=NEW)
    assert answer.status_code == 201
    vehicle = {"id": 1, **NEW, "status": "planned", "station": 0, "visit": 0}
    vehicle["stopped"] = False
    assert answer.json() == vehicle
    assert client.get("/api/vehicles/1").json() == vehicle
    noted = owner.execute("select vehicle_id, actor, action from audit_log").fetchall()
    assert noted == [(1, "unidentified", "create")]


def test_the_api_has_only_the_permissions_of_app(client: TestClient) -> None:
    with app.state.pool.connection() as connection:
        assert connection.execute("select current_user").fetchone() == ("app",)
    assert client.get("/api/vehicles").status_code == 200


def test_a_hundred_requests_at_once_all_finish(client: TestClient) -> None:
    # Without turns, those waiting for a connection leave no thread to the others.
    together = Barrier(100)

    def ask(_: int) -> int:
        together.wait()
        return client.get("/api/vehicles").status_code

    with ThreadPoolExecutor(100) as people:
        assert set(people.map(ask, range(100))) == {200}


def test_slow_senders_do_not_take_the_turns(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(logs, "SECONDS_PER_REQUEST", 1)
    arrived = Semaphore(0)

    async def never_finish() -> Message:
        arrived.release()
        await asyncio.sleep(2)
        return {"type": "http.disconnect"}

    async def ignore(_: Message) -> None:
        pass

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/vehicles",
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
    }
    assert client.portal is not None
    for _ in range(CONNECTIONS):
        client.portal.start_task_soon(app, dict(scope), never_finish, ignore)
    assert all(arrived.acquire(timeout=5) for _ in range(CONNECTIONS))
    assert client.get("/api/vehicles").status_code == 200


def test_waiting_for_a_turn_has_a_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(plant.database, "SECONDS_FOR_A_TURN", 0.3)
    turns = asyncio.Semaphore(0)
    monkeypatch.setattr(app.state, "turns", turns)
    answer = client.get("/api/vehicles")
    found = problem(answer, "service_unavailable")
    assert "retry-after" in answer.headers
    (cause,) = [each for each in lines(caplog) if "cause" in each]
    assert "no turn in 0.3 seconds" in str(cause["cause"])
    assert cause["request_id"] == found.request_id
    assert client.portal is not None
    client.portal.call(turns.release)
    assert client.get("/api/vehicles").status_code == 200


def test_a_slow_database_does_not_reject_those_who_wait(
    client: TestClient, database: str
) -> None:
    def ask(_: int) -> int:
        return client.get("/api/vehicles").status_code

    with ThreadPoolExecutor(30) as people, closing(connect(database)) as other:
        with other.transaction():
            other.execute("lock table vehicle")
            waiting = people.map(ask, range(30))
            # Longer than the wait for a connection, shorter than the wait for a turn.
            time.sleep(3)
        assert set(waiting) == {200}


def test_every_connection_notices_a_silent_cut(client: TestClient) -> None:
    assert client.get("/api/vehicles").status_code == 200
    with app.state.pool.connection() as connection:
        used = connection.info.get_parameters()
    # In seconds, except the last one, in milliseconds.
    expected = {
        "connect_timeout": "5",
        "keepalives_idle": "4",
        "keepalives_interval": "2",
        "keepalives_count": "3",
        "tcp_user_timeout": "10000",
    }
    assert {name: used.get(name) for name in expected} == expected


def test_the_list_gives_the_newest_first_in_pages(client: TestClient) -> None:
    assert client.get("/api/vehicles").json() == {"items": [], "next": None}
    for number in range(1, 6):
        client.post("/api/vehicles", json={**NEW, "number": f"V-{number}"})
    pages = []
    query = "limit=2"
    while query:
        page = client.get(f"/api/vehicles?{query}").json()
        pages.append([vehicle["number"] for vehicle in page["items"]])
        query = f"limit=2&before={page['next']}" if page["next"] else ""
    assert pages == [["V-5", "V-4"], ["V-3", "V-2"], ["V-1"]]
    # An exact page is also the last one.
    assert client.get("/api/vehicles?limit=5").json()["next"] is None


def test_a_page_has_50_vehicles_unless_told(
    client: TestClient, owner: Connection
) -> None:
    owner.execute(
        "insert into vehicle (number, model, manual_version)"
        " select v::text, 'M1', '1.0' from generate_series(1, 51) v"
    )
    page = client.get("/api/vehicles").json()
    assert (len(page["items"]), page["next"]) == (50, 2)


def test_the_stopped_vehicles_are_those_of_the_definition(
    client: TestClient, owner: Connection
) -> None:
    runpy.run_path("performance/load.py")["load"](owner, 20_000)
    expected = owner.execute(
        "select distinct vehicle_id from defect join vehicle on vehicle.id = vehicle_id"
        " where defect.status = 'open'"
        " and vehicle.status not in ('scrapped', 'ready_for_sale') order by 1 desc"
    ).fetchall()
    # Several pages, and at least one scrapped vehicle that must not be here.
    assert len(expected) > 20
    assert owner.execute(
        "select from defect join vehicle on vehicle.id = vehicle_id"
        " where defect.status = 'open' and vehicle.status = 'scrapped'"
    ).fetchall()
    found, before = [], LAST_ID
    while before:
        address = f"/api/vehicles?stopped=true&limit=20&before={before}"
        page = client.get(address).json()
        found += page["items"]
        before = page["next"]
    assert [(vehicle["id"],) for vehicle in found] == expected
    assert all(vehicle["stopped"] for vehicle in found)


def test_a_scrapped_vehicle_with_an_open_defect_is_not_stopped(
    client: TestClient,
) -> None:
    client.post("/api/vehicles", json=NEW)
    client.post("/api/vehicles/1/moves", json={"status": "in_assembly", "station": 1})
    client.post("/api/vehicles/1/defects", json={"description": "Bent chassis"})
    for status in ("in_rework", "scrapped"):
        assert client.get("/api/vehicles/1").json()["stopped"]
        client.post("/api/vehicles/1/moves", json={"status": status})
    vehicle = client.get("/api/vehicles/1").json()
    assert (vehicle["status"], vehicle["stopped"]) == ("scrapped", False)
    assert client.get("/api/vehicles").json()["items"] == [vehicle]


def test_a_vehicle_is_stopped_until_its_last_defect_is_resolved(
    client: TestClient,
) -> None:
    client.post("/api/vehicles", json=NEW)
    for text in ("Late noise", "Loose screw"):
        client.post("/api/vehicles/1/defects", json={"description": text})

    def is_stopped() -> bool:
        (listed,) = client.get("/api/vehicles").json()["items"]
        read = client.get("/api/vehicles/1").json()
        assert listed == read
        only_stopped = client.get("/api/vehicles?stopped=true").json()["items"]
        assert only_stopped == [read] * read["stopped"]
        return read["stopped"]

    assert is_stopped()
    client.post("/api/defects/1/resolution")
    assert is_stopped()
    client.post("/api/defects/2/resolution")
    assert not is_stopped()


def test_a_repeated_number_is_rejected_and_not_noted(
    client: TestClient, owner: Connection
) -> None:
    client.post("/api/vehicles", json=NEW)
    problem(client.post("/api/vehicles", json=NEW), "vehicle_number_key")
    count = "select (select count(*) from vehicle), (select count(*) from audit_log)"
    assert owner.execute(count).fetchone() == (1, 1)


def test_an_unexpected_error_saves_nothing_and_shows_nothing_internal(
    client: TestClient, owner: Connection, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    owner.execute("revoke insert on audit_log from app")
    answer = client.post("/api/vehicles", json=NEW)
    found = problem(answer, "internal_error")
    assert "audit_log" not in answer.text
    assert owner.execute("select count(*) from vehicle").fetchone() == (0,)
    cause, request = lines(caplog)
    assert "permission denied for table audit_log" in str(cause["cause"])
    assert cause["request_id"] == request["request_id"] == found.request_id


@pytest.mark.parametrize(
    ("change", "field", "code"),
    [
        ({"number": None}, "number", "string_type"),
        ({"number": 7}, "number", "string_type"),
        ({"number": ""}, "number", "string_too_short"),
        ({"model": "   "}, "model", "string_too_short"),
        ({"manual_version": "1" * 101}, "manual_version", "string_too_long"),
        ({"number": "secret\x00"}, "number", "string_pattern_mismatch"),
        ({"number": "secret\nline"}, "number", "string_pattern_mismatch"),
        ({"number": "V\u0085-1"}, "number", "string_pattern_mismatch"),
        ({"number": "V\u2028-1"}, "number", "string_pattern_mismatch"),
        ({"number": "V-1\ufe0f"}, "number", "string_pattern_mismatch"),
        ({"number": "V 1"}, "number", "string_pattern_mismatch"),
        ({"model": "M\u200b1"}, "model", "string_pattern_mismatch"),
        ({"model": "M\u20281"}, "model", "string_pattern_mismatch"),
        ({"status": "released"}, "status", "extra_forbidden"),
        ({"id": 9}, "id", "extra_forbidden"),
    ],
)
def test_a_wrong_field_is_named(
    client: TestClient, change: dict[str, object], field: str, code: str
) -> None:
    answer = client.post("/api/vehicles", json={**NEW, **change})
    (wrong,) = problem(answer, "invalid_request").errors or []
    assert (wrong.location, wrong.field, wrong.code) == ("body", field, code)
    assert "secret" not in answer.text


def test_every_wrong_field_is_listed(client: TestClient) -> None:
    found = problem(client.post("/api/vehicles", json={}), "invalid_request")
    assert [(each.field, each.code) for each in found.errors or []] == [
        ("number", "missing"),
        ("model", "missing"),
        ("manual_version", "missing"),
    ]


@pytest.mark.parametrize(
    ("address", "location", "field"),
    [
        ("/api/vehicles?limit=0", "query", "limit"),
        ("/api/vehicles?limit=101", "query", "limit"),
        ("/api/vehicles?before=0", "query", "before"),
        (f"/api/vehicles?before={2**53}", "query", "before"),
        (f"/api/vehicles?before={2**63}", "query", "before"),
        ("/api/vehicles?befor=51", "query", "befor"),
        ("/api/vehicles?stopped=perhaps", "query", "stopped"),
        ("/api/vehicles/0", "path", "vehicle_id"),
        (f"/api/vehicles/{2**53}", "path", "vehicle_id"),
        (f"/api/vehicles/{2**63}", "path", "vehicle_id"),
        ("/api/vehicles/one", "path", "vehicle_id"),
    ],
)
def test_a_wrong_address_names_its_field(
    client: TestClient, address: str, location: str, field: str
) -> None:
    (wrong,) = problem(client.get(address), "invalid_request").errors or []
    assert (wrong.location, wrong.field) == (location, field)


@pytest.mark.parametrize(
    ("method", "address", "body", "code"),
    [
        ("GET", "/api/vehicles/1", b"", "vehicle_not_found"),
        ("GET", "/api/nothing", b"", "not_found"),
        ("DELETE", "/api/vehicles", b"", "method_not_allowed"),
        ("POST", "/api/vehicles", b"{", "invalid_request"),
        ("POST", "/api/vehicles", b"\xff", "malformed_request"),
        ("POST", "/api/vehicles", b'{"number": "\\ud800"}', "invalid_request"),
        ("POST", "/api/vehicles", b" " * (MAX_BODY_BYTES + 1), "request_too_large"),
    ],
)
def test_other_errors_have_the_same_shape(
    client: TestClient, method: str, address: str, body: bytes, code: str
) -> None:
    headers = {"Content-Type": "application/json"}
    answer = client.request(method, address, content=body, headers=headers)
    problem(answer, code)


def test_a_wrong_method_says_which_ones_are_allowed(client: TestClient) -> None:
    answer = client.delete("/api/vehicles")
    problem(answer, "method_not_allowed")
    assert answer.headers["allow"] == "GET, POST"
    assert client.delete("/api/vehicles/1").headers["allow"] == "GET"


def test_a_broken_json_does_not_name_a_field(client: TestClient) -> None:
    headers = {"Content-Type": "application/json"}
    answer = client.post("/api/vehicles", content=b"{", headers=headers)
    (wrong,) = problem(answer, "invalid_request").errors or []
    assert (wrong.location, wrong.field, wrong.code) == ("body", "", "json_invalid")


def test_a_request_too_large_is_stopped_also_if_it_hides_its_size(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    pieces = (b" " * 1024 for _ in range(MAX_BODY_BYTES // 1024 + 1))
    headers = {"Content-Type": "application/json"}
    answer = client.post("/api/vehicles", content=pieces, headers=headers)
    assert "content-length" not in answer.request.headers
    problem(answer, "request_too_large")
    (line,) = lines(caplog)
    assert (line["status"], line["error"]) == (413, "request_too_large")


def test_a_query_that_takes_too_long_is_stopped(
    database: str, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    monkeypatch.setattr(plant.database, "SECONDS_PER_QUERY", 1)
    client = request.getfixturevalue("client")
    with closing(connect(database)) as other, other.transaction():
        other.execute("lock table vehicle")
        answer = client.post("/api/vehicles", json=NEW)
    problem(answer, "service_unavailable")
    assert answer.headers["retry-after"] == "5"
    assert client.post("/api/vehicles", json=NEW).status_code == 201


def test_without_a_free_connection_it_does_not_wait_forever(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    monkeypatch.setattr(plant.database, "SECONDS_FOR_A_CONNECTION", 0.5)
    client = request.getfixturevalue("client")
    pool = app.state.pool
    pool.wait()
    taken = [pool.getconn(timeout=5) for _ in range(pool.max_size)]
    problem(client.get("/api/vehicles"), "service_unavailable")
    for connection in taken:
        pool.putconn(connection)
    assert client.get("/api/vehicles").status_code == 200


def test_it_starts_without_the_database_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(plant.database, "SECONDS_FOR_A_CONNECTION", 0.5)
    nowhere = make_conninfo(ADMINISTRATOR, host="localhost", port="1")
    monkeypatch.setenv("DATABASE_URL", nowhere)
    with TestClient(app) as client:
        problem(client.get("/api/vehicles"), "service_unavailable")


def test_a_connection_lost_while_idle_is_replaced(
    client: TestClient, owner: Connection
) -> None:
    assert client.get("/api/vehicles").status_code == 200
    owner.execute(
        "select pg_terminate_backend(pid) from pg_stat_activity"
        " where datname = current_database() and pid <> pg_backend_pid()"
    )
    assert client.get("/api/vehicles").status_code == 200


def test_it_recovers_soon_after_a_long_cut(
    database: str, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    monkeypatch.setattr(plant.database, "SECONDS_FOR_A_CONNECTION", 0.5)
    monkeypatch.setattr(plant.database, "SECONDS_RECONNECTING", 1)
    name = str(conninfo_to_dict(database)["dbname"])
    allow = sql.SQL("alter database {} with allow_connections {}")
    client = request.getfixturevalue("client")
    app.state.pool.wait()
    with closing(connect(ADMINISTRATOR)) as administrator:
        administrator.execute(allow.format(sql.Identifier(name), sql.SQL("false")))
        administrator.execute(
            "select pg_terminate_backend(pid) from pg_stat_activity where datname = %s",
            (name,),
        )
        end = time.monotonic() + 4
        while time.monotonic() < end:
            problem(client.get("/api/vehicles"), "service_unavailable")
        administrator.execute(allow.format(sql.Identifier(name), sql.SQL("true")))
    # By default the next attempt would be 3 seconds later, and longer after each one.
    answers = [client.get("/api/vehicles").status_code for _ in range(3)]
    assert answers[-1] == 200


def test_the_log_leaves_out_the_wrong_data_that_postgresql_repeats(
    owner: Connection,
) -> None:
    with pytest.raises(database_errors.InvalidTextRepresentation) as error:
        owner.execute("select 'private'::int")
    assert "private" in str(error.value)
    assert "private" not in logs.explain(error.value).partition("\n")[0]


def test_nothing_is_saved_after_giving_up(
    client: TestClient, database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(logs, "SECONDS_PER_REQUEST", 0.3)
    with (
        ThreadPoolExecutor(1) as person,
        closing(connect(database)) as other,
    ):
        with other.transaction():
            other.execute("lock table vehicle")
            waiting = person.submit(client.post, "/api/vehicles", json=NEW)
            time.sleep(1)
        problem(waiting.result(), "service_unavailable")
        assert other.execute("select count(*) from vehicle").fetchone() == (0,)
    assert client.get("/api/vehicles").status_code == 200


def test_the_server_writes_its_log_as_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # As in the server, where nobody has prepared the log before.
    monkeypatch.setattr(logging.root, "handlers", [])
    monkeypatch.setattr(logging.root, "level", logging.root.level)
    nowhere = make_conninfo(ADMINISTRATOR, host="localhost", port="1")
    monkeypatch.setenv("DATABASE_URL", nowhere)
    with TestClient(app) as client:
        client.get("/api/nothing")
    written = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    (line,) = [each for each in written if each["message"] == "request"]
    assert (line["path"], line["error"]) == ("/api/nothing", "not_found")


def test_each_request_leaves_one_line_without_what_it_carried(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    first = client.post("/api/vehicles", json={**NEW, "number": "private-1"})
    second = client.get("/api/vehicles/9?token=private-2")
    created, missing = lines(caplog)
    assert "private" not in f"{created}{missing}"
    assert created["request_id"] == first.headers["x-request-id"]
    assert missing["request_id"] == second.headers["x-request-id"]
    assert created["request_id"] != missing["request_id"]
    assert (created["method"], created["path"], created["status"]) == (
        "POST",
        "/api/vehicles",
        201,
    )
    assert (created["error"], missing["error"]) == (None, "vehicle_not_found")
    assert isinstance(created["milliseconds"], float)


def test_a_broken_rule_without_its_error_is_a_mistake_of_ours(
    client: TestClient, owner: Connection, caplog: pytest.LogCaptureFixture
) -> None:
    owner.execute("alter table vehicle add constraint short check (length(model) < 2)")
    answer = client.post("/api/vehicles", json=NEW)
    problem(answer, "internal_error")
    assert "short" not in answer.text
    logged = str(lines(caplog))
    assert 'violates check constraint "short"' in logged
    # PostgreSQL adds the whole row to its message.
    assert NEW["number"] not in logged


def test_a_mistake_in_the_code_is_logged_without_its_data() -> None:
    try:
        int("private")
    except ValueError as error:
        cause = logs.explain(error)
    assert cause.startswith("ValueError: message left out")
    assert "test_api.py" in cause
    assert "invalid literal" not in cause


def test_the_document_of_errors_is_up_to_date() -> None:
    assert Path(errors.DOCUMENT).read_text() == errors.describe()


def test_every_rule_of_the_database_has_its_error(owner: Connection) -> None:
    rules = owner.execute(
        "select conname from pg_constraint where contype in ('c', 'f', 'u', 'x')"
        " and connamespace = 'public'::regnamespace"
        " union select relname from pg_index join pg_class on oid = indexrelid"
        " where indisunique and not indisprimary"
        " and relnamespace = 'public'::regnamespace"
        " union select (regexp_matches(prosrc, 'constraint = ''(\\w+)''', 'g'))[1]"
        " from pg_proc where pronamespace = 'public'::regnamespace"
    ).fetchall()
    # The API checks the data before, or `app` has no permission to break them. If one
    # is broken, it is a mistake of ours: `internal_error`. The routes that receive a
    # vehicle or a step must find it first: `vehicle_not_found`.
    ours = {
        "audit_log_vehicle_id_fkey",
        "defect_description_check",
        "defect_status_check",
        "defect_vehicle_fixed",
        "defect_vehicle_id_fkey",
        "step_completion_step_id_fkey",
        "step_completion_vehicle_id_fkey",
        "step_station_check",
        "vehicle_initial_state",
    }
    assert {name for (name,) in rules} - set(errors.ERRORS) == ours


def test_the_contract_declares_only_our_errors() -> None:
    contract = app.openapi()
    for path in contract["paths"].values():
        for operation in path.values():
            failures = {
                code: list(answer["content"])
                for code, answer in operation["responses"].items()
                if not code.startswith("2")
            }
            assert failures == {"default": [errors.MEDIA_TYPE]}
    code = contract["components"]["schemas"]["Problem"]["properties"]["code"]
    assert code["enum"] == list(errors.ERRORS)

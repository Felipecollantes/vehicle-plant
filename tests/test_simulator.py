"""Prove the simulator against the real API, on a free port, with a real database."""

import socket
import sys
from collections.abc import Generator, Iterator
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from threading import Thread
from uuid import uuid4

import pytest
import uvicorn
from conftest import ADMINISTRATOR, Connection, connect
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import BaseModel

from plant import simulator
from plant.api import app
from plant.simulator import (
    ROUTE,
    Api,
    Place,
    Plan,
    Summary,
    UnexpectedAnswerError,
    Vehicle,
    make_plan,
    simulate,
)

SEED = 7


@contextmanager
def serve(database: str) -> Generator[str]:
    """Start the API as `app` on a free port and return its address."""
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv(
            "DATABASE_URL", make_conninfo(database, options="-c role=app")
        )
        server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False))
        # It already listens: the first call waits there until the API is ready.
        # As TCP by name, or asyncio sends the answers with a delay of 40 ms.
        with socket.socket(proto=socket.IPPROTO_TCP) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            thread = Thread(target=server.run, args=([listener],))
            thread.start()
            try:
                yield f"127.0.0.1:{listener.getsockname()[1]}"
            finally:
                server.should_exit = True
                thread.join()


@pytest.fixture
def server(database: str) -> Iterator[str]:
    with serve(database) as address:
        yield address


@pytest.fixture
def other_database(database: str) -> Iterator[str]:
    """Copy the new database, before anybody uses it."""
    name = f"test_plant_{uuid4().hex}"
    source = sql.Identifier(database.split("dbname=")[1].split()[0])
    with closing(connect(ADMINISTRATOR)) as administrator:
        administrator.execute(
            sql.SQL("create database {} template {}").format(
                sql.Identifier(name), source
            )
        )
        try:
            yield make_conninfo(database, dbname=name)
        finally:
            administrator.execute(
                sql.SQL("drop database {} with (force)").format(sql.Identifier(name))
            )


def history(database: str) -> list[tuple[object, ...]]:
    """Return everything that happened, in order."""
    with closing(connect(database)) as reader:
        return reader.execute(
            "select number, action from audit_log"
            " join vehicle on vehicle.id = vehicle_id order by audit_log.id"
        ).fetchall()


def test_nineteen_vehicles_finish_and_one_is_stopped_with_its_defect(
    server: str, owner: Connection
) -> None:
    summary = simulate(server, SEED, 20, "SIM")
    ready = owner.execute(
        "select number from vehicle where status = 'ready_for_sale' order by id"
    ).fetchall()
    assert [number for (number,) in ready] == summary.finished
    assert len(summary.finished) == 19
    stopped = owner.execute(
        "select number, vehicle.status, station, description from vehicle"
        " join defect on vehicle_id = vehicle.id where defect.status = 'open'"
    ).fetchall()
    assert stopped == [(summary.stopped, *summary.place, summary.defect)]
    assert summary.reason == "vehicle_open_defects"
    assert owner.execute("select count(*) from vehicle").fetchone() == (20,)
    # Some came back from rework: they entered more than the five stations.
    repaired = owner.execute(
        "select id, visit > 5 from vehicle where id in"
        " (select vehicle_id from defect where status = 'resolved')"
    ).fetchall()
    plans = [make_plan(SEED, position, "SIM") for position in range(20)]
    planned = [plan for plan in plans if plan.has_defect]
    assert len(repaired) == len([p for p in planned if p.number != summary.stopped])
    assert len(repaired) >= 5
    assert all(came_back for _, came_back in repaired)


def test_the_same_seed_repeats_everything_in_another_database(
    database: str, other_database: str
) -> None:
    results: list[Summary] = []
    for each in (database, other_database):
        with serve(each) as address:
            results.append(simulate(address, SEED, 20, "SIM"))
    assert results[0] == results[1]
    assert history(database) == history(other_database)


def test_only_another_seed_takes_another_path_in_the_same_database(
    server: str, owner: Connection
) -> None:
    paths = []
    for seed, prefix in ((SEED, "A"), (SEED, "B"), (SEED + 1, "C")):
        simulate(server, seed, 5, prefix)
        # Only the moves: the notes of the defects carry their id, always different.
        moves = owner.execute(
            "select action from audit_log join vehicle on vehicle.id = vehicle_id"
            " where action like 'move%%' and starts_with(number, %s)"
            " order by audit_log.id",
            (prefix,),
        ).fetchall()
        paths.append(moves)
    assert paths[0] == paths[1]
    assert paths[1] != paths[2]


def test_a_repeated_number_stops_it(server: str) -> None:
    simulate(server, SEED, 1, "SIM")
    with pytest.raises(
        UnexpectedAnswerError, match=r"expected 201, got 409.*number_key"
    ):
        simulate(server, SEED, 1, "SIM")


def test_a_plant_that_lets_the_defect_through_stops_it(
    server: str, owner: Connection
) -> None:
    owner.execute("alter table vehicle disable trigger guard")
    with pytest.raises(UnexpectedAnswerError, match="expected 409, got 200"):
        simulate(server, SEED, 20, "SIM")
    assert owner.execute("select count(*) from vehicle").fetchone() == (1,)


def test_a_move_that_does_not_move_stops_it(server: str, owner: Connection) -> None:
    owner.execute(
        "create function stay() returns trigger language plpgsql as"
        " $$ begin return old; end $$"
    )
    owner.execute(
        "create trigger zz_stay before update on vehicle"
        " for each row execute function stay()"
    )
    with pytest.raises(UnexpectedAnswerError, match="moves: expected .*got .*planned"):
        simulate(server, SEED, 20, "SIM")


def stop_at_the_first_station(_seed: int, _position: int, prefix: str) -> Plan:
    return Plan(f"{prefix}-001", has_defect=True, found=0, back=0, defect="Loose screw")


def test_a_refused_vehicle_that_moves_stops_it(
    server: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def move_and_refuse(api: Api, vehicle: str, place: Place) -> str:
        api.move(vehicle, Place("in_rework", place.station - 1))
        return simulator.OPEN_DEFECTS

    monkeypatch.setattr(Api, "try_to_advance", move_and_refuse)
    monkeypatch.setattr(simulator, "make_plan", stop_at_the_first_station)
    with pytest.raises(UnexpectedAnswerError, match="GET .*got .*in_rework"):
        simulate(server, SEED, 1, "SIM")


def test_with_any_seed_some_vehicles_are_repaired() -> None:
    for seed in range(100):
        plans = [make_plan(seed, position, "SIM") for position in range(20)]
        # One of them can be the one that stays stopped.
        assert sum(plan.has_defect for plan in plans) >= 6


class NumberedVehicle(BaseModel):
    number: int


def test_a_text_does_not_pass_for_a_number(server: str) -> None:
    with closing(HTTPConnection(server, timeout=5)) as connection:
        api = Api(connection)
        vehicle = api.create("7")
        with pytest.raises(UnexpectedAnswerError, match="valid integer"):
            api.ask(f"GET {vehicle}", 200, NumberedVehicle)


def test_an_answer_with_the_right_status_is_also_read(server: str) -> None:
    with closing(HTTPConnection(server, timeout=5)) as connection:
        api = Api(connection)
        vehicle = api.create("V-001")
        with pytest.raises(UnexpectedAnswerError, match="got vehicle_station"):
            api.try_to_advance(vehicle, ROUTE[1])
        with pytest.raises(UnexpectedAnswerError, match="got .*status='planned'"):
            api.verify(vehicle, ROUTE[0])
        # A page, not the JSON of the API.
        with pytest.raises(UnexpectedAnswerError, match="Invalid JSON"):
            api.ask("GET /docs", 200, Vehicle)


def test_a_server_that_does_not_answer_stops_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator, "SECONDS_PER_CALL", 0.2)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        address = f"127.0.0.1:{silent.getsockname()[1]}"
        with pytest.raises(UnexpectedAnswerError, match="no answer: TimeoutError"):
            simulate(address, SEED, 20, "SIM")
    with pytest.raises(
        UnexpectedAnswerError, match="no answer: ConnectionRefusedError"
    ):
        simulate(address, SEED, 20, "SIM")


def launch(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> None:
    monkeypatch.setattr(sys, "argv", ["simulator", *arguments])
    simulator.main()


def test_the_command_says_how_many_finished_and_which_one_is_stopped(
    server: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    launch(monkeypatch, f"http://{server}", str(SEED))
    finished, stopped = capsys.readouterr().out.splitlines()
    assert finished == "19 of 20 vehicles are ready for sale."
    assert "is stopped in" in stopped
    assert "vehicle_open_defects" in stopped
    with pytest.raises(SystemExit, match="The simulator stopped"):
        launch(monkeypatch, f"http://{server}", str(SEED))


@pytest.mark.parametrize(
    "arguments",
    [
        ("localhost:8000", "7"),
        ("https://localhost:8000", "7"),
        ("http://localhost:8000/api", "7"),
        ("http://localhost:8000", "seven"),
        ("http://localhost:port", "7"),
        ("http://local host:8000", "7"),
        ("http://", "7"),
    ],
)
def test_wrong_arguments_are_rejected(
    monkeypatch: pytest.MonkeyPatch, arguments: tuple[str, ...]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        launch(monkeypatch, *arguments)
    assert stopped.value.code == 2

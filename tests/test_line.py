"""Prove the summary of the line, `GET /api/line`, with a real PostgreSQL."""

import runpy
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from conftest import Connection
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo
from test_database import move, open_defect, plant_defect, resolve, vehicle_in

from plant.api import app
from plant.line import SUMMARY


def place(status: str, station: int, vehicles: int, stopped: int) -> dict[str, object]:
    return {
        "status": status,
        "station": station,
        "vehicles": vehicles,
        "stopped": stopped,
    }


def stopped_in_assembly(owner: Connection, number: str) -> int:
    vehicle = vehicle_in(owner, "planned", number)
    move(owner, vehicle, "in_assembly", 1)
    open_defect(owner, vehicle)
    return vehicle


def numbers_of_first_stopped(client: TestClient) -> list[str]:
    return [each["number"] for each in client.get("/api/line").json()["first_stopped"]]


def test_each_place_has_its_vehicles_and_its_stopped_ones_in_a_fixed_order(
    client: TestClient, owner: Connection
) -> None:
    vehicle_in(owner, "released", "V-001")
    vehicle_in(owner, "planned", "V-002")
    open_defect(owner, vehicle_in(owner, "in_testing", "V-003"))
    # The same station 5 as the one on the bench.
    vehicle_in(owner, "in_assembly", "V-004")
    vehicle_in(owner, "in_assembly", "V-005")
    stopped_in_assembly(owner, "V-006")
    vehicle_in(owner, "on_hold", "V-007")
    vehicle_in(owner, "in_rework", "V-008")
    vehicle_in(owner, "in_inspection", "V-009")
    assert client.get("/api/line").json()["places"] == [
        place("in_assembly", 1, 1, 1),
        place("in_assembly", 5, 2, 0),
        place("in_inspection", 5, 1, 0),
        place("in_rework", 5, 1, 0),
        place("in_testing", 5, 1, 1),
        place("on_hold", 5, 1, 0),
        place("planned", 0, 1, 0),
        place("released", 5, 1, 0),
    ]


def test_finished_vehicles_are_neither_counted_nor_listed(
    client: TestClient, owner: Connection
) -> None:
    scrapped = vehicle_in(owner, "in_rework", "V-001")
    open_defect(owner, scrapped)
    move(owner, scrapped, "scrapped", 5)
    vehicle_in(owner, "ready_for_sale", "V-002")
    # The rules prevent it: it would be a broken rule, not a stopped vehicle.
    plant_defect(owner, vehicle_in(owner, "ready_for_sale", "V-003"))
    assert client.get("/api/line").json() == {"places": [], "first_stopped": []}


def test_a_stopped_vehicle_says_where_it_is_and_its_open_defects(
    client: TestClient, owner: Connection
) -> None:
    vehicle = vehicle_in(owner, "planned", "VH-0012")
    move(owner, vehicle, "in_assembly", 1)
    move(owner, vehicle, "in_assembly", 2)
    resolved = open_defect(owner, vehicle)
    for _ in range(3):
        open_defect(owner, vehicle)
    resolve(owner, resolved)
    assert client.get("/api/line").json() == {
        "places": [place("in_assembly", 2, 1, 1)],
        "first_stopped": [
            {
                "id": 1,
                "number": "VH-0012",
                "status": "in_assembly",
                "station": 2,
                "open_defects": 3,
            }
        ],
    }


def test_the_oldest_open_defect_goes_first_and_a_resolved_one_does_not_count(
    client: TestClient, owner: Connection
) -> None:
    first = vehicle_in(owner, "in_testing", "V-001")
    second = vehicle_in(owner, "in_testing", "V-002")
    third = vehicle_in(owner, "in_testing", "V-003")
    # The oldest defect of all, but resolved.
    resolve(owner, open_defect(owner, first))
    open_defect(owner, second)
    open_defect(owner, third)
    open_defect(owner, first)
    # A newer one does not move a vehicle back.
    open_defect(owner, second)
    assert numbers_of_first_stopped(client) == ["V-002", "V-003", "V-001"]


def test_only_the_first_10_stopped_vehicles_are_listed(
    client: TestClient, owner: Connection
) -> None:
    vehicles = {
        number: vehicle_in(owner, "in_testing", f"V-{number:02}")
        for number in range(1, 13)
    }
    # An order that follows neither the id nor the number. The last two stay out.
    for number in (7, 2, 11, 5, 12, 1, 8, 3, 10, 6, 9, 4):
        open_defect(owner, vehicles[number])
    assert numbers_of_first_stopped(client) == [
        "V-07",
        "V-02",
        "V-11",
        "V-05",
        "V-12",
        "V-01",
        "V-08",
        "V-03",
        "V-10",
        "V-06",
    ]
    assert client.get("/api/line").json()["places"] == [place("in_testing", 5, 12, 12)]


def test_both_parts_agree_while_others_write(
    client: TestClient, owner: Connection
) -> None:
    for number in range(8):
        stopped_in_assembly(owner, f"V-{number}")
    enough = Event()

    def write() -> None:
        while not enough.is_set():
            for status in ("resolved", "open"):
                for defect in range(1, 9):
                    owner.execute(
                        "update defect set status = %s where id = %s", (status, defect)
                    )

    with ThreadPoolExecutor(1) as pool:
        writer = pool.submit(write)
        try:
            answers = [client.get("/api/line").json() for _ in range(200)]
        finally:
            enough.set()
        writer.result()
    for answer in answers:
        counted = sum(each["stopped"] for each in answer["places"])
        assert counted == len(answer["first_stopped"])


def test_an_empty_plant_has_two_empty_lists(client: TestClient) -> None:
    answer = client.get("/api/line")
    assert answer.status_code == 200
    assert answer.json() == {"places": [], "first_stopped": []}


def test_the_answer_is_never_kept(client: TestClient) -> None:
    assert client.get("/api/line").headers["cache-control"] == "no-store"


def test_the_contract_has_the_closed_list_of_statuses() -> None:
    schemas = app.openapi()["components"]["schemas"]
    statuses = schemas["VehicleOut"]["properties"]["status"]
    assert schemas["PlaceOut"]["properties"]["status"] == statuses
    assert schemas["StoppedOut"]["properties"]["status"] == statuses


def test_the_measurement_times_the_statement_of_the_api() -> None:
    queries = runpy.run_path("performance/measure.py")["QUERIES"]
    assert queries["Summary of the line"] is SUMMARY


def test_the_api_does_not_compile_its_queries_even_if_the_server_would(
    database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = make_conninfo(database, options="-c role=app -c jit=on")
    monkeypatch.setenv("DATABASE_URL", address)
    with TestClient(app), app.state.pool.connection() as connection:
        found = connection.execute("select current_user, current_setting('jit')")
        assert found.fetchall() == [("app", "off")]


def test_the_measurement_does_not_compile_its_queries_either(
    database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = make_conninfo(database, options="-c jit=on")
    monkeypatch.setenv("PERFORMANCE_DATABASE_URL", address)
    time_one_person = runpy.run_path("performance/measure.py")["time_one_person"]
    # No seconds of waiting: only the fewest runs it does.
    monkeypatch.setitem(time_one_person.__globals__, "SECONDS", 0)
    fails_with_jit = sql.SQL("select 1 / (current_setting('jit') = 'off')::int")
    assert len(time_one_person(0, fails_with_jit, [1])) == 20

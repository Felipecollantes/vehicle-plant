"""Prove, through the API, how a vehicle goes through the plant."""

import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from conftest import Connection, connect
from fastapi.testclient import TestClient
from httpx2 import Response as Answer
from test_api import problem

STATIONS = range(1, 6)
AFTER_ASSEMBLY = ["in_testing", "in_inspection", "released", "ready_for_sale"]


def new_vehicle(client: TestClient, number: str = "V-001") -> str:
    new = {"number": number, "model": "M1", "manual_version": "1.0"}
    return f"/api/vehicles/{client.post('/api/vehicles', json=new).json()['id']}"


def move(
    client: TestClient, vehicle: str, status: str, station: int | None = None
) -> Answer:
    place = {"status": status} | ({"station": station} if station else {})
    return client.post(f"{vehicle}/moves", json=place)


def mark_all(client: TestClient, vehicle: str) -> None:
    for step in client.get(f"{vehicle}/steps").json():
        answer = client.post(
            f"{vehicle}/step-completions", json={"step_id": step["id"]}
        )
        assert answer.status_code == 201


def vehicle_at(client: TestClient, station: int, number: str = "V-001") -> str:
    vehicle = new_vehicle(client, number)
    for each in range(1, station + 1):
        mark_all(client, vehicle)
        assert move(client, vehicle, "in_assembly", each).status_code == 200
    return vehicle


def place_of(client: TestClient, vehicle: str) -> tuple[str, int]:
    found = client.get(vehicle).json()
    return found["status"], found["station"]


def test_a_vehicle_goes_through_the_whole_plant_and_everything_is_noted(
    client: TestClient, owner: Connection
) -> None:
    vehicle = vehicle_at(client, 5)
    mark_all(client, vehicle)
    for status in AFTER_ASSEMBLY:
        answer = move(client, vehicle, status)
        assert (answer.status_code, answer.json()["status"]) == (200, status)
    noted = owner.execute("select action from audit_log order by id").fetchall()
    expected = ["create"]
    for station in STATIONS:
        expected += [
            f"move to in_assembly, station {station}",
            f"complete step {station * 2 - 1}",
            f"complete step {station * 2}",
        ]
    expected += [f"move to {status}, station 5" for status in AFTER_ASSEMBLY]
    assert [action for (action,) in noted] == expected


@pytest.mark.parametrize("station", STATIONS)
def test_no_station_is_left_with_a_step_pending(
    client: TestClient, owner: Connection, station: int
) -> None:
    vehicle = vehicle_at(client, station)
    first, second = client.get(f"{vehicle}/steps").json()
    following = ("in_testing", None) if station == 5 else ("in_assembly", station + 1)
    for step in (first, second):
        problem(move(client, vehicle, *following), "vehicle_pending_steps")
        client.post(f"{vehicle}/step-completions", json={"step_id": step["id"]})
    assert place_of(client, vehicle) == ("in_assembly", station)
    count = "select count(*) from audit_log where action like 'move%%'"
    assert owner.execute(count).fetchone() == (station,)
    assert move(client, vehicle, *following).status_code == 200


def test_after_rework_the_steps_are_marked_again(client: TestClient) -> None:
    vehicle = vehicle_at(client, 2)
    mark_all(client, vehicle)
    # With a step pending it can also go to rework.
    assert move(client, vehicle, "in_assembly", 3).status_code == 200
    assert move(client, vehicle, "in_rework").status_code == 200
    assert client.get(f"{vehicle}/steps").json() == []
    move(client, vehicle, "in_assembly", 2)
    steps = client.get(f"{vehicle}/steps").json()
    assert [step["completed_at"] for step in steps] == [None, None]
    problem(move(client, vehicle, "in_assembly", 3), "vehicle_pending_steps")
    mark_all(client, vehicle)
    assert move(client, vehicle, "in_assembly", 3).status_code == 200


def test_the_steps_say_who_marked_them(client: TestClient) -> None:
    vehicle = vehicle_at(client, 1)
    answer = client.post(f"{vehicle}/step-completions", json={"step_id": 1})
    first, second = answer.json()
    assert first["completed_by"] == "unidentified"
    assert first["completed_at"] is not None
    assert second == {
        "id": 2,
        "station": 1,
        "description": "Conectar los cables de la batería",
        "manual_section": "M1 §1.2",
        "completed_by": None,
        "completed_at": None,
    }
    assert client.get(f"{vehicle}/steps").json() == answer.json()


def test_the_steps_of_another_vehicle_do_not_count(client: TestClient) -> None:
    mark_all(client, vehicle_at(client, 1, "V-001"))
    vehicle = vehicle_at(client, 1, "V-002")
    problem(move(client, vehicle, "in_assembly", 2), "vehicle_pending_steps")


def test_a_step_is_not_marked_twice(client: TestClient, owner: Connection) -> None:
    vehicle = vehicle_at(client, 1)
    address = f"{vehicle}/step-completions"
    assert client.post(address, json={"step_id": 1}).status_code == 201
    problem(client.post(address, json={"step_id": 1}), "step_completion_once")
    count = "select count(*) from audit_log where action = 'complete step 1'"
    assert owner.execute(count).fetchone() == (1,)


@pytest.mark.parametrize("step", [3, 999])
def test_only_the_steps_of_its_station_are_marked(
    client: TestClient, step: int
) -> None:
    vehicle = vehicle_at(client, 1)
    answer = client.post(f"{vehicle}/step-completions", json={"step_id": step})
    problem(answer, "step_not_in_station")


def test_no_step_is_marked_outside_assembly(client: TestClient) -> None:
    vehicle = vehicle_at(client, 1)
    move(client, vehicle, "in_rework")
    answer = client.post(f"{vehicle}/step-completions", json={"step_id": 1})
    problem(answer, "step_not_in_station")


def test_repeating_a_move_changes_nothing(
    client: TestClient, owner: Connection
) -> None:
    vehicle = vehicle_at(client, 1)
    before = client.get(vehicle).json()
    answer = move(client, vehicle, "in_assembly", 1)
    assert (answer.status_code, answer.json()) == (200, before)
    count = "select count(*) from audit_log where action like 'move%%'"
    assert owner.execute(count).fetchone() == (1,)


@pytest.mark.parametrize(
    ("status", "station", "code"),
    [
        # The database speaks first: the pending steps do not matter for these.
        ("in_assembly", 3, "vehicle_station"),
        ("in_testing", None, "vehicle_station"),
        ("released", None, "vehicle_transition"),
        ("scrapped", None, "vehicle_transition"),
    ],
)
def test_a_forbidden_move_says_which_rule_it_breaks(
    client: TestClient, status: str, station: int | None, code: str
) -> None:
    vehicle = vehicle_at(client, 1)
    problem(move(client, vehicle, status, station), code)
    assert place_of(client, vehicle) == ("in_assembly", 1)


def test_an_open_defect_stops_the_move(client: TestClient, owner: Connection) -> None:
    vehicle = vehicle_at(client, 1)
    mark_all(client, vehicle)
    owner.execute("insert into defect (vehicle_id, description) values (1, 'Noise')")
    problem(move(client, vehicle, "in_assembly", 2), "vehicle_open_defects")
    assert move(client, vehicle, "in_rework").status_code == 200


@pytest.mark.parametrize(
    "place",
    [
        {"status": "in_assembly"},
        {"status": "in_testing", "station": 5},
        {"status": "in_assembly", "station": 0},
        {"status": "in_assembly", "station": 6},
        {"status": "planned"},
        {"status": "in_testing", "visit": 9},
        {},
    ],
)
def test_a_destination_that_does_not_exist_is_not_valid(
    client: TestClient, place: dict[str, object]
) -> None:
    vehicle = new_vehicle(client)
    problem(client.post(f"{vehicle}/moves", json=place), "invalid_request")


@pytest.mark.parametrize(
    ("method", "action", "body"),
    [
        ("GET", "steps", None),
        ("POST", "step-completions", {"step_id": 1}),
        ("POST", "moves", {"status": "in_testing"}),
    ],
)
def test_an_unknown_vehicle_does_not_exist_for_any_route(
    client: TestClient, method: str, action: str, body: dict[str, object] | None
) -> None:
    answer = client.request(method, f"/api/vehicles/9/{action}", json=body)
    problem(answer, "vehicle_not_found")


def test_twenty_presses_at_once_have_one_effect(
    client: TestClient, owner: Connection
) -> None:
    vehicle = vehicle_at(client, 1)
    with ThreadPoolExecutor(20) as people:
        answers = list(
            people.map(
                lambda _: (
                    client.post(
                        f"{vehicle}/step-completions", json={"step_id": 1}
                    ).status_code
                ),
                range(20),
            )
        )
        assert sorted(answers) == [201] + [409] * 19
        mark_all_but_first = {"step_id": 2}
        client.post(f"{vehicle}/step-completions", json=mark_all_but_first)
        moves = list(
            people.map(
                lambda _: move(client, vehicle, "in_assembly", 2).status_code, range(20)
            )
        )
    assert moves == [200] * 20
    assert client.get(vehicle).json()["visit"] == 2
    count = "select count(*) from audit_log where action like 'move%%'"
    assert owner.execute(count).fetchone() == (2,)


def test_a_mark_waits_for_the_move_in_progress(
    client: TestClient, database: str, owner: Connection
) -> None:
    vehicle = vehicle_at(client, 1)
    with closing(connect(database)) as other, ThreadPoolExecutor(1) as person:
        with other.transaction():
            other.execute("update vehicle set station = 2 where id = 1")
            late = person.submit(
                client.post, f"{vehicle}/step-completions", json={"step_id": 1}
            )
            time.sleep(0.3)
            assert not late.done()
        # The vehicle left the station while it waited: that step is no longer its own.
        problem(late.result(), "step_not_in_station")
    assert owner.execute("select count(*) from step_completion").fetchone() == (0,)

"""Prove, through the API, that a defect stops its vehicle until it is resolved."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import Connection
from fastapi.testclient import TestClient
from test_api import problem
from test_journey import mark_all, move, new_vehicle, vehicle_at

from plant.api import app


def open_defect(client: TestClient, vehicle: str, words: str = "Loose screw") -> str:
    answer = client.post(f"{vehicle}/defects", json={"description": words})
    assert answer.status_code == 201
    return f"/api/defects/{answer.json()['id']}"


def actions(owner: Connection) -> list[object]:
    rows = owner.execute("select action from audit_log order by id").fetchall()
    return [action for (action,) in rows]


def test_a_defect_stops_its_vehicle_until_it_is_resolved(
    client: TestClient, owner: Connection
) -> None:
    vehicle = vehicle_at(client, 1)
    mark_all(client, vehicle)
    defect = open_defect(client, vehicle)
    problem(move(client, vehicle, "in_assembly", 2), "vehicle_open_defects")
    assert client.post(f"{defect}/resolution").json()["status"] == "resolved"
    assert move(client, vehicle, "in_assembly", 2).status_code == 200
    assert actions(owner)[-3:] == [
        "open defect 1",
        "resolve defect 1",
        "move to in_assembly, station 2",
    ]


def test_every_defect_has_to_be_resolved(client: TestClient) -> None:
    vehicle = vehicle_at(client, 1)
    mark_all(client, vehicle)
    first, second = open_defect(client, vehicle), open_defect(client, vehicle)
    client.post(f"{first}/resolution")
    problem(move(client, vehicle, "in_assembly", 2), "vehicle_open_defects")
    client.post(f"{second}/resolution")
    assert move(client, vehicle, "in_assembly", 2).status_code == 200


def test_a_defect_does_not_stop_another_vehicle(client: TestClient) -> None:
    vehicle = vehicle_at(client, 1, "V-001")
    mark_all(client, vehicle)
    open_defect(client, new_vehicle(client, "V-002"))
    assert move(client, vehicle, "in_assembly", 2).status_code == 200


def test_the_words_of_the_person_are_kept(client: TestClient) -> None:
    vehicle = new_vehicle(client)
    words = "Strange noise\r\nin front\nwhen braking 👨\u200d🔧"
    answer = client.post(f"{vehicle}/defects", json={"description": f"  {words}\n"})
    assert answer.json() == {
        "id": 1,
        "vehicle_id": 1,
        "description": words,
        "component": None,
        "kind": None,
        "severity": None,
        "status": "open",
    }


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"description": ""},
        {"description": " \n "},
        {"description": "\u200b"},
        {"description": "a" * 2001},
        {"description": "a\x00"},
        {"description": "a\x1b[2J"},
        {"description": "a", "status": "resolved"},
        {"description": "a", "photo": "/etc/passwd"},
    ],
)
def test_a_defect_without_valid_words_is_rejected(
    client: TestClient, body: dict[str, str]
) -> None:
    vehicle = new_vehicle(client)
    problem(client.post(f"{vehicle}/defects", json=body), "invalid_request")


def test_the_list_gives_the_newest_first_and_only_of_its_vehicle(
    client: TestClient,
) -> None:
    vehicle, other = new_vehicle(client, "V-001"), new_vehicle(client, "V-002")
    for each in (vehicle, other, vehicle, vehicle):
        open_defect(client, each)
    first = client.get(f"{vehicle}/defects?limit=2").json()
    assert [defect["id"] for defect in first["items"]] == [4, 3]
    second = client.get(f"{vehicle}/defects?limit=2&before={first['next']}").json()
    assert [defect["id"] for defect in second["items"]] == [1]
    assert second["next"] is None
    # An exact page is also the last one.
    assert client.get(f"{vehicle}/defects?limit=3").json()["next"] is None


def test_a_released_vehicle_accepts_no_defect_until_it_is_on_hold(
    client: TestClient,
) -> None:
    vehicle = vehicle_at(client, 5)
    mark_all(client, vehicle)
    for status in ("in_testing", "in_inspection", "released"):
        move(client, vehicle, status)
    answer = client.post(f"{vehicle}/defects", json={"description": "Late noise"})
    problem(answer, "defect_vehicle_closed")
    move(client, vehicle, "on_hold")
    open_defect(client, vehicle)
    problem(move(client, vehicle, "in_inspection"), "vehicle_open_defects")


def test_twenty_resolutions_at_once_are_noted_once(
    client: TestClient, owner: Connection
) -> None:
    defect = open_defect(client, new_vehicle(client))
    with ThreadPoolExecutor(20) as people:
        answers = list(
            people.map(lambda _: client.post(f"{defect}/resolution"), range(20))
        )
    assert {answer.status_code for answer in answers} == {200}
    assert {answer.json()["status"] for answer in answers} == {"resolved"}
    assert actions(owner).count("resolve defect 1") == 1


def test_a_resolved_defect_is_not_opened_again(client: TestClient) -> None:
    defect = open_defect(client, new_vehicle(client))
    client.post(f"{defect}/resolution")
    # Only the last one changes a defect that exists. Another one needs permission here.
    routes = {
        (method, path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if "defects" in path
    }
    assert routes == {
        ("get", "/api/vehicles/{vehicle_id}/defects"),
        ("post", "/api/vehicles/{vehicle_id}/defects"),
        ("post", "/api/defects/{defect_id}/resolution"),
    }
    assert client.post(f"{defect}/resolution").json()["status"] == "resolved"


def test_the_same_words_open_another_defect(client: TestClient) -> None:
    vehicle = new_vehicle(client)
    client.post(f"{open_defect(client, vehicle)}/resolution")
    open_defect(client, vehicle)
    defects = client.get(f"{vehicle}/defects").json()["items"]
    assert [(each["id"], each["status"]) for each in defects] == [
        (2, "open"),
        (1, "resolved"),
    ]


@pytest.mark.parametrize(
    ("method", "address", "code"),
    [
        ("GET", "/api/vehicles/9/defects", "vehicle_not_found"),
        ("POST", "/api/vehicles/9/defects", "vehicle_not_found"),
        ("POST", "/api/defects/9/resolution", "defect_not_found"),
    ],
)
def test_what_does_not_exist_says_so(
    client: TestClient, method: str, address: str, code: str
) -> None:
    body = {"description": "a"} if method == "POST" else None
    problem(client.request(method, address, json=body), code)

"""Time what the API answers to several people at once, with the invented plant."""

import json
import os
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
from functools import partial
from http.client import HTTPConnection
from itertools import chain
from statistics import quantiles
from typing import LiteralString
from uuid import uuid4

import psycopg

ADDRESS = os.environ.get(
    "PERFORMANCE_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/postgres"
)
# Its own port, so that it never fills the database used for work.
SERVER = os.environ.get("PERFORMANCE_API", "localhost:8001")

SECONDS = 3
PEOPLE = (8, 40, 100)
# The people are shared out, so that the program that asks is not the slow one.
PROCESSES = 4

ALL = "select id::int from vehicle"
LAST = "select id::int, number from vehicle order by id desc limit 1"
# With any other, the API answers an empty list without looking for its steps.
WITH_STEPS = "select id::int from vehicle where status = 'in_assembly'"
WITH_DEFECTS = "select distinct vehicle_id::int from defect"
# What is asked, and for which vehicles.
READINGS: dict[str, tuple[str, LiteralString]] = {
    "First page of vehicles": ("/api/vehicles", ALL),
    "A page in the middle": ("/api/vehicles?before={vehicle}", ALL),
    "One vehicle": ("/api/vehicles/{vehicle}", ALL),
    "Its steps": ("/api/vehicles/{vehicle}/steps", WITH_STEPS),
    "Its defects": ("/api/vehicles/{vehicle}/defects", WITH_DEFECTS),
}
CREATE = "Create a vehicle"


def check_same_database(vehicle: int, number: str) -> None:
    """Stop before creating vehicles in the database of another server."""
    with closing(HTTPConnection(SERVER, timeout=30)) as connection:
        connection.request("GET", f"/api/vehicles/{vehicle}")
        found = json.load(connection.getresponse()).get("number")
    if found != number:
        raise SystemExit(f"{SERVER} uses another database: nothing was timed")


def ask(connection: HTTPConnection, name: str, vehicle: int) -> None:
    if name == CREATE:
        new = {"number": uuid4().hex, "model": "M1", "manual_version": "1.0"}
        headers = {"Content-Type": "application/json"}
        connection.request("POST", "/api/vehicles", json.dumps(new), headers)
    else:
        connection.request("GET", READINGS[name][0].format(vehicle=vehicle))
    answer = connection.getresponse()
    answer.read()
    if answer.status not in (200, 201):
        raise RuntimeError(f"{name}, vehicle {vehicle}: answered {answer.status}")


def time_one_person(name: str, vehicles: Sequence[int], person: int) -> list[float]:
    """Return the milliseconds of each request."""
    times: list[float] = []
    with closing(HTTPConnection(SERVER, timeout=30)) as connection:
        end = time.perf_counter() + SECONDS
        while time.perf_counter() < end:
            # It jumps all over the table, instead of reading always the same rows.
            turn = len(times) * max(PEOPLE) + person
            vehicle = vehicles[turn * 611_953 % len(vehicles)]
            start = time.perf_counter()
            ask(connection, name, vehicle)
            times.append((time.perf_counter() - start) * 1000)
    return times


def time_group(name: str, vehicles: Sequence[int], people: range) -> list[float]:
    with ThreadPoolExecutor(len(people)) as pool:
        groups = pool.map(partial(time_one_person, name, vehicles), people)
        return list(chain.from_iterable(groups))


def main() -> None:
    with closing(psycopg.connect(ADDRESS)) as connection:
        chosen = {
            name: [row[0] for row in connection.execute(query)]
            for name, (_, query) in READINGS.items()
        }
        last = connection.execute(LAST).fetchone()
    if last is None or not all(chosen.values()):
        raise SystemExit("Vehicles are missing: run performance/load.py first")
    check_same_database(*last)
    with ProcessPoolExecutor(PROCESSES) as pool:
        # Creating goes last and does not look at the vehicle.
        for name, vehicles in [*chosen.items(), (CREATE, [0])]:
            print(f"\n## {name}")
            for people in PEOPLE:
                groups = [range(first, people, PROCESSES) for first in range(PROCESSES)]
                start = time.perf_counter()
                parts = pool.map(partial(time_group, name, vehicles), groups)
                times = list(chain.from_iterable(parts))
                # Longer than `SECONDS`: each person finishes the last request.
                rate = len(times) / (time.perf_counter() - start)
                p95 = quantiles(times, n=20)[-1]
                print(f"{people} at once: p95 {p95:.0f} ms, {rate:.0f} per second")


if __name__ == "__main__":
    main()

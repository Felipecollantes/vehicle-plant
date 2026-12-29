"""Time what the API answers to several people at once, with the invented plant."""

import json
import os
import sys
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
from functools import partial
from http.client import HTTPConnection
from itertools import chain
from statistics import quantiles
from uuid import uuid4

import psycopg

ADDRESS = os.environ.get(
    "PERFORMANCE_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/postgres"
)

SECONDS = 3
PEOPLE = (8, 40, 100)
# The people are shared out, so that the program that asks is not the slow one.
PROCESSES = 4

type Answers = list[tuple[int, float]]

READINGS = {
    "First page of vehicles": "/api/vehicles",
    "A page in the middle": "/api/vehicles?before={vehicle}",
    "One vehicle": "/api/vehicles/{vehicle}",
    "Its steps": "/api/vehicles/{vehicle}/steps",
    "Its defects": "/api/vehicles/{vehicle}/defects",
}
CREATE = "Create a vehicle"
# Only a vehicle in assembly has steps: with any other, the API does not look for them.
WITH_STEPS = "select id::int from vehicle where status = 'in_assembly'"
ALL = "select id::int from vehicle"


def ask(connection: HTTPConnection, name: str, vehicle: int) -> int:
    """Make a request and return its status."""
    if name == CREATE:
        new = {"number": uuid4().hex, "model": "M1", "manual_version": "1.0"}
        headers = {"Content-Type": "application/json"}
        connection.request("POST", "/api/vehicles", json.dumps(new), headers)
    else:
        connection.request("GET", READINGS[name].format(vehicle=vehicle))
    answer = connection.getresponse()
    answer.read()
    return answer.status


def time_one_person(
    server: str, name: str, vehicles: Sequence[int], person: int
) -> Answers:
    answers: Answers = []
    with closing(HTTPConnection(server, timeout=30)) as connection:
        end = time.perf_counter() + SECONDS
        while time.perf_counter() < end:
            # It jumps all over the table, instead of reading always the same rows.
            turn = len(answers) * max(PEOPLE) + person
            vehicle = vehicles[turn * 611_953 % len(vehicles)]
            start = time.perf_counter()
            status = ask(connection, name, vehicle)
            answers.append((status, (time.perf_counter() - start) * 1000))
    return answers


def time_group(
    server: str, name: str, vehicles: Sequence[int], people: range
) -> Answers:
    with ThreadPoolExecutor(len(people)) as pool:
        times = pool.map(partial(time_one_person, server, name, vehicles), people)
        return list(chain.from_iterable(times))


def main() -> None:
    server = sys.argv[1]
    with closing(psycopg.connect(ADDRESS)) as connection:
        with_steps = [row[0] for row in connection.execute(WITH_STEPS)]
        every = [row[0] for row in connection.execute(ALL)]
    if not with_steps:
        raise SystemExit("No vehicles: run performance/load.py first")
    with ProcessPoolExecutor(PROCESSES) as pool:
        for name in [*READINGS, CREATE]:
            print(f"\n## {name}")
            vehicles = with_steps if name == "Its steps" else every
            for people in PEOPLE:
                groups = [range(first, people, PROCESSES) for first in range(PROCESSES)]
                parts = pool.map(partial(time_group, server, name, vehicles), groups)
                answers = list(chain.from_iterable(parts))
                p95 = quantiles([each for _, each in answers], n=20)[-1]
                statuses = dict(Counter(status for status, _ in answers))
                print(
                    f"{people} at once: p95 {p95:.0f} ms,"
                    f" {len(answers) / SECONDS:.0f} per second, {statuses}"
                )


if __name__ == "__main__":
    main()

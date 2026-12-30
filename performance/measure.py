"""Time what the screens ask, for one person and for several, and show the plans."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from statistics import quantiles

import psycopg
from psycopg import sql
from psycopg.rows import TupleRow

from plant.database import turn_off_jit
from plant.line import SUMMARY
from plant.vehicles import LAST_ID, PAGE_OF_ALL, PAGE_OF_STOPPED, STOPPED

ADDRESS = os.environ.get(
    "PERFORMANCE_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/postgres"
)
SECONDS = 5
MINIMUM_RUNS = 20
PEOPLE = (1, 8)

type Query = sql.SQL | sql.Composed

QUERIES: dict[str, Query] = {
    "Stopped vehicles by station": sql.SQL("""
select station, count(*) from vehicle where {stopped}
group by station order by station
""").format(stopped=STOPPED),
    # The one of the monitor of the line.
    "Summary of the line": SUMMARY,
    # The two of the list of the API. Everybody asks for the first page, and it has the most work:
    # the newest vehicles are the ones in production.
    "First page of vehicles": PAGE_OF_ALL,
    "First page of stopped vehicles": PAGE_OF_STOPPED,
    "History of a vehicle": sql.SQL("""
select happened_at, actor, action from audit_log
where vehicle_id = %(vehicle)s order by happened_at desc, id desc limit 50
"""),
    "Defects of a vehicle": sql.SQL("""
select id, description, component, kind, severity, status from defect
where vehicle_id = %(vehicle)s order by id
"""),
    "Advance a vehicle": sql.SQL("""
update vehicle set station = station + 1 where id = %(vehicle)s
returning station
"""),
}
# Those that `Advance a vehicle` can move: it is undone after timing it.
READY_TO_ADVANCE = """
select id::int from vehicle
where status = 'in_assembly' and station < 5 and not exists (
  select 1 from defect where vehicle_id = vehicle.id and defect.status = 'open'
)
"""
ALL = "select id::int from vehicle"


def choose(vehicle: int) -> dict[str, int]:
    """Return the values for any of the queries."""
    return {"vehicle": vehicle, "before": LAST_ID, "limit": 51}


def connect() -> psycopg.Connection[TupleRow]:
    """Connect with the settings of the API that change how long a query takes."""
    connection = psycopg.connect(ADDRESS, autocommit=True)
    turn_off_jit(connection)
    return connection


def time_one_person(person: int, query: Query, vehicles: list[int]) -> list[float]:
    """Return the milliseconds of each run, jumping all over the table."""
    times: list[float] = []
    with closing(connect()) as connection:
        end = time.perf_counter() + SECONDS
        while len(times) < MINIMUM_RUNS or time.perf_counter() < end:
            run = len(times) * max(PEOPLE) + person
            vehicle = vehicles[run * 611_953 % len(vehicles)]
            with connection.transaction(force_rollback=True):
                start = time.perf_counter()
                connection.execute(query, choose(vehicle)).fetchall()
                times.append((time.perf_counter() - start) * 1000)
    return times


def time_people(people: int, query: Query, vehicles: list[int]) -> str:
    with ThreadPoolExecutor(people) as pool:
        runs = pool.map(
            lambda person: time_one_person(person, query, vehicles), range(people)
        )
        times = [each for person in runs for each in person]
    median, p95 = quantiles(times, n=2)[0], quantiles(times, n=20)[-1]
    return (
        f"{people} at once: median {median:.1f} ms, p95 {p95:.1f} ms, {len(times)} runs"
    )


def main() -> None:
    with closing(connect()) as connection:
        ready = [row[0] for row in connection.execute(READY_TO_ADVANCE)]
        every = [row[0] for row in connection.execute(ALL)]
        if not ready:
            raise SystemExit("No vehicles: run performance/load.py first")
        for name, query in QUERIES.items():
            vehicles = ready if name == "Advance a vehicle" else every
            print(f"\n## {name}")
            for people in PEOPLE:
                print(time_people(people, query, vehicles))
            with connection.transaction(force_rollback=True):
                plan = connection.execute(
                    sql.SQL("explain (analyze, buffers, costs off) {query}").format(
                        query=query
                    ),
                    choose(vehicles[len(vehicles) // 2]),
                )
                print("\n".join(str(line) for (line,) in plan))


if __name__ == "__main__":
    main()

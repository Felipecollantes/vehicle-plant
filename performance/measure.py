"""Time what the screens ask, for one person and for several, and show the plans."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from statistics import quantiles

import psycopg

ADDRESS = os.environ.get(
    "PERFORMANCE_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/postgres"
)
SECONDS = 5
MINIMUM_RUNS = 20
PEOPLE = (1, 8)

QUERIES = {
    # Rule 3 leaves no open defect on a vehicle ready for sale. Saying so here lets
    # PostgreSQL use the index of unfinished vehicles and skip the other 98%.
    "Stopped vehicles by station": """
select station, count(*) from vehicle
where status not in ('ready_for_sale', 'scrapped') and exists (
  select 1 from defect where vehicle_id = vehicle.id and defect.status = 'open'
)
group by station order by station
""",
    "History of a vehicle": """
select happened_at, actor, action from audit_log
where vehicle_id = %(vehicle)s order by happened_at desc, id desc limit 50
""",
    "Defects of a vehicle": """
select id, description, component, kind, severity, status from defect
where vehicle_id = %(vehicle)s order by id
""",
    "Advance a vehicle": """
update vehicle set station = station + 1 where id = %(vehicle)s
returning station
""",
}
# Those that `Advance a vehicle` can move: it is undone after timing it.
READY_TO_ADVANCE = """
select id::int from vehicle
where status = 'in_assembly' and station < 5 and not exists (
  select 1 from defect where vehicle_id = vehicle.id and defect.status = 'open'
)
"""
ALL = "select id::int from vehicle"


def time_one_person(person: int, query: str, vehicles: list[int]) -> list[float]:
    """Return the milliseconds of each run, jumping all over the table."""
    times: list[float] = []
    with closing(psycopg.connect(ADDRESS, autocommit=True)) as connection:
        end = time.perf_counter() + SECONDS
        while len(times) < MINIMUM_RUNS or time.perf_counter() < end:
            run = len(times) * max(PEOPLE) + person
            vehicle = vehicles[run * 611_953 % len(vehicles)]
            with connection.transaction(force_rollback=True):
                start = time.perf_counter()
                connection.execute(query.encode(), {"vehicle": vehicle}).fetchall()
                times.append((time.perf_counter() - start) * 1000)
    return times


def time_people(people: int, query: str, vehicles: list[int]) -> str:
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
    with closing(psycopg.connect(ADDRESS, autocommit=True)) as connection:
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
                    f"explain (analyze, buffers, costs off) {query}".encode(),
                    {"vehicle": vehicles[len(vehicles) // 2]},
                )
                print("\n".join(str(line) for (line,) in plan))


if __name__ == "__main__":
    main()

"""Time the queries of the screens and show how PostgreSQL runs them."""

import os
import time
from contextlib import closing
from statistics import quantiles

import psycopg

ADDRESS = os.environ.get(
    "PERFORMANCE_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/postgres"
)
SECONDS_PER_QUERY = 15
MINIMUM_RUNS = 20
MAXIMUM_RUNS = 2000

QUERIES = {
    "Stopped vehicles by station": """
select station, count(*) from vehicle
where status <> 'scrapped' and exists (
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
}

type Connection = psycopg.Connection[tuple[object, ...]]


def vehicle_for(run: int, vehicles: int) -> int:
    """Jump all over the table, the same way each time, so nothing is ready in memory."""
    return run * 611_953 % vehicles + 1


def time_query(connection: Connection, query: str, vehicles: int) -> list[float]:
    """Return the milliseconds of each run."""
    times: list[float] = []
    end = time.perf_counter() + SECONDS_PER_QUERY
    while len(times) < MINIMUM_RUNS or (
        time.perf_counter() < end and len(times) < MAXIMUM_RUNS
    ):
        values = {"vehicle": vehicle_for(len(times), vehicles)}
        start = time.perf_counter()
        connection.execute(query.encode(), values).fetchall()
        times.append((time.perf_counter() - start) * 1000)
    return times


def main() -> None:
    with closing(psycopg.connect(ADDRESS, autocommit=True)) as connection:
        row = connection.execute("select count(*)::int from vehicle").fetchone()
        if row is None or not isinstance(row[0], int) or row[0] == 0:
            raise SystemExit("No vehicles: run performance/load.py first")
        vehicles = row[0]
        for name, query in QUERIES.items():
            times = time_query(connection, query, vehicles)
            p95 = quantiles(times, n=20)[-1]
            median = quantiles(times, n=2)[0]
            print(
                f"\n## {name}\n{len(times)} runs: median {median:.1f} ms, "
                f"p95 {p95:.1f} ms, worst {max(times):.1f} ms"
            )
            plan = connection.execute(
                f"explain (analyze, buffers, costs off) {query}".encode(),
                {"vehicle": vehicle_for(1, vehicles)},
            )
            print("\n".join(str(line) for (line,) in plan))


if __name__ == "__main__":
    main()

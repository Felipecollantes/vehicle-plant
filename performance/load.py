"""Fill an empty database with an invented plant: five years of vehicles.

One vehicle starts every 158 seconds. Each has 20 events, 500 starts apart, so the
events of many vehicles are mixed in the table, as in a real plant. The newest
vehicles are still in production; the rest are finished.
"""

import os
import sys
import time
from contextlib import closing

import psycopg

ADDRESS = os.environ.get(
    "PERFORMANCE_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/postgres"
)

# `progress` is the last event of a vehicle, from 0 (planned) to 19 (ready for sale).
VEHICLES = """
insert into vehicle (number, model, manual_version, status, station)
select
  'V-' || lpad(v::text, 7, '0'),
  (array['compact', 'sedan', 'van'])[v %% 3 + 1],
  '2026.' || v %% 4 + 1,
  case
    when progress = 0 then 'planned'
    when progress = 19 and v %% 100 = 7 then 'scrapped'
    when progress = 19 and v %% 1000 = 1 then 'on_hold'
    when progress = 19 then 'ready_for_sale'
    when progress = 18 then 'released'
    when v %% 10 = 0 then 'in_rework'
    when progress = 17 then 'in_inspection'
    when progress = 16 then 'in_testing'
    else 'in_assembly'
  end,
  least(5, (progress + 2) / 3)
from generate_series(1, %(vehicles)s::int) v,
  lateral (select least(19, (%(vehicles)s::int - v) / 500) as progress) p
order by v
"""
# Many resolved defects, and few open ones: only where the rules allow them.
DEFECTS = """
insert into defect (vehicle_id, description, component, kind, severity, status)
select id, 'Invented defect found on vehicle ' || number, 'door', 'fit', 'minor',
  case
    when status in ('on_hold', 'scrapped') then 'open'
    when status not in ('planned', 'released', 'ready_for_sale') and id %% 5 = 0
      then 'open'
    else 'resolved'
  end
from vehicle
where status <> 'planned' and (id %% 3 = 0 or id %% 5 = 0
  or status in ('on_hold', 'scrapped'))
order by id
"""
EVENTS = """
insert into audit_log (vehicle_id, actor, action, happened_at)
select start - 500 * event, 'operator-' || start %% 200,
  case
    when event = 0 then 'create'
    when event > 15 or event %% 3 = 1 then 'advance'
    else 'complete_step'
  end,
  now() - (%(vehicles)s::int - start) * interval '158 seconds'
    + event * interval '1 second'
from generate_series(1, %(vehicles)s::int) start,
  lateral generate_series(0, least(19, (start - 1) / 500)) event
"""


def load(connection: psycopg.Connection[tuple[object, ...]], vehicles: int) -> None:
    if connection.execute("select 1 from vehicle limit 1").fetchone():
        sys.exit("The database already has vehicles: nothing was loaded")
    with connection.transaction():
        # Without vehicles these are empty, but an interrupted load has used up numbers,
        # and the events need vehicles numbered from 1.
        connection.execute(
            "truncate vehicle, defect, step_completion, audit_log restart identity"
        )
        # Switches off the guards and the foreign keys, only here: a vehicle would have
        # to go through the whole plant. tests/test_database.py checks the result.
        connection.execute("set local session_replication_role = replica")
        for statement in (VEHICLES, DEFECTS, EVENTS):
            connection.execute(statement, {"vehicles": vehicles})
    connection.execute("vacuum analyze")


def main() -> None:
    start = time.perf_counter()
    with closing(psycopg.connect(ADDRESS, autocommit=True)) as connection:
        load(connection, 1_000_000)
    print(f"Loaded in {time.perf_counter() - start:.0f} s")


if __name__ == "__main__":
    main()

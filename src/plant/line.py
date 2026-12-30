"""Summarise the line for the monitor of the plant."""

from fastapi import APIRouter, Response
from psycopg import sql
from psycopg.rows import class_row
from pydantic import BaseModel

from plant.database import Database
from plant.vehicles import STOPPED, UNFINISHED, Status

# One statement, so both parts see the same data while others write. A defect has no
# date: the oldest is the one with the lowest id.
SUMMARY = sql.SQL("""
with line as (
  select id, number, status, station, {stopped} as stopped
  from vehicle where {unfinished}
), places as (
  select status, station, count(*) as vehicles,
    count(*) filter (where stopped) as stopped
  from line group by status, station
), first_stopped as (
  select line.id, number, line.status, station, count(*) as open_defects,
    min(defect.id) as oldest
  from line join defect on vehicle_id = line.id and defect.status = 'open'
  where stopped
  group by line.id, number, line.status, station
  order by oldest limit 10
)
select
  (select coalesce(json_agg(places order by status, station), '[]') from places)
    as places,
  (select coalesce(json_agg(first_stopped order by oldest), '[]') from first_stopped)
    as first_stopped
""").format(stopped=STOPPED, unfinished=UNFINISHED)

router = APIRouter(prefix="/line", tags=["line"])


class PlaceOut(BaseModel):
    """The vehicles with one status at one station."""

    status: Status
    station: int
    vehicles: int
    stopped: int


class StoppedOut(BaseModel):
    id: int
    number: str
    status: Status
    station: int
    open_defects: int


class LineOut(BaseModel):
    """`first_stopped` has at most 10, the one with the oldest open defect first."""

    places: list[PlaceOut]
    first_stopped: list[StoppedOut]


@router.get("")
def read_line(database: Database, response: Response) -> LineOut:
    """Return the vehicles that are not finished, by place, and the first stopped."""
    response.headers["Cache-Control"] = "no-store"
    with database.cursor(row_factory=class_row(LineOut)) as cursor:
        # Without a table to read from, it always gives exactly one row.
        (line,) = cursor.execute(SUMMARY).fetchall()
    return line

"""Create and list vehicles."""

from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query
from psycopg import sql
from psycopg.rows import class_row, scalar_row
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from plant.database import Connection, Database
from plant.errors import PlantError

# Until step 1e nobody signs in, and nobody writes their own name.
UNIDENTIFIED = "unidentified"
# The largest number that JavaScript, and so the web, counts without mistakes.
LAST_ID = 2**53 - 1

# Where a person can move a vehicle. It is born `planned`, and nobody returns it there.
type Destination = Literal[
    "in_assembly",
    "in_testing",
    "in_inspection",
    "released",
    "ready_for_sale",
    "in_rework",
    "on_hold",
    "scrapped",
]
# Every status of a vehicle.
Status = Literal["planned"] | Destination

# Without control characters: PostgreSQL rejects some, and a log could be forged.
Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
        pattern=r"^[^\p{C}\p{Zl}\p{Zp}]*$",
    ),
]
# Only visible ASCII without spaces: two different numbers never look the same.
Number = Annotated[
    str, StringConstraints(min_length=1, max_length=100, pattern="^[!-~]*$")
]
Id = Annotated[int, Path(ge=1, le=LAST_ID)]

# Written like the index `vehicle_unfinished`: that lets PostgreSQL skip the finished
# vehicles.
UNFINISHED = sql.SQL("status not in ('ready_for_sale', 'scrapped')")
# The definition of docs/domain.md.
STOPPED = sql.SQL(
    "{unfinished} and exists ("
    " select from defect where vehicle_id = vehicle.id and defect.status = 'open')"
).format(unfinished=UNFINISHED)
SELECT = sql.SQL(
    "select id, number, model, manual_version, status, station, visit,"
    " {stopped} as stopped from vehicle"
).format(stopped=STOPPED)
PAGE = sql.SQL(
    "{select} where id < %(before)s and {chosen} order by id desc limit %(limit)s"
)
PAGE_OF_ALL = PAGE.format(select=SELECT, chosen=sql.SQL("true"))
PAGE_OF_STOPPED = PAGE.format(select=SELECT, chosen=STOPPED)

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


class VehicleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: Number
    model: Text
    manual_version: Text


class PageIn(BaseModel):
    """`before` leaves out that vehicle and the newer ones."""

    model_config = ConfigDict(extra="forbid")

    before: int = Field(LAST_ID, ge=1, le=LAST_ID)
    limit: int = Field(50, ge=1, le=100)


class VehiclePageIn(PageIn):
    """`stopped` leaves only the vehicles that are."""

    stopped: bool = False


class VehicleOut(BaseModel):
    id: int
    number: str
    model: str
    manual_version: str
    status: Status
    station: int
    # How many times it has entered a station: marks of other visits do not count.
    visit: int
    # With an open defect and not finished: the web does not work it out again.
    stopped: bool


class VehiclePage(BaseModel):
    """`next` is the `before` of the following page, or nothing in the last one."""

    items: list[VehicleOut]
    next: int | None


def note(database: Connection, vehicle: int, action: str) -> None:
    database.execute(
        "insert into audit_log (vehicle_id, actor, action) values (%s, %s, %s)",
        (vehicle, UNIDENTIFIED, action),
    )


@router.post("", status_code=201)
def create_vehicle(new: VehicleIn, database: Database) -> VehicleOut:
    with database.cursor(row_factory=scalar_row) as cursor:
        (vehicle_id,) = cursor.execute(
            "insert into vehicle (number, model, manual_version) values (%s, %s, %s)"
            " returning id",
            (new.number, new.model, new.manual_version),
        ).fetchall()
    note(database, vehicle_id, "create")
    return read_vehicle(vehicle_id, database)


@router.get("")
def list_vehicles(
    database: Database, page: Annotated[VehiclePageIn, Query()]
) -> VehiclePage:
    """Return the newest first."""
    query = PAGE_OF_STOPPED if page.stopped else PAGE_OF_ALL
    with database.cursor(row_factory=class_row(VehicleOut)) as cursor:
        # One more than asked says whether there is another page.
        rows = cursor.execute(
            query, {"before": page.before, "limit": page.limit + 1}
        ).fetchall()
    items = rows[: page.limit]
    return VehiclePage(
        items=items, next=items[-1].id if len(rows) > page.limit else None
    )


@router.get("/{vehicle_id}")
def read_vehicle(vehicle_id: Id, database: Database) -> VehicleOut:
    with database.cursor(row_factory=class_row(VehicleOut)) as cursor:
        vehicle = cursor.execute(
            sql.SQL("{select} where id = %s").format(select=SELECT),
            (vehicle_id,),
        ).fetchone()
    if vehicle is None:
        raise PlantError("vehicle_not_found")
    return vehicle

"""Mark the steps of a station and move a vehicle through the plant."""

from datetime import datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter
from psycopg.rows import class_row
from pydantic import BaseModel, ConfigDict, Field, model_validator

from plant.database import Connection, Database
from plant.errors import PlantError
from plant.vehicles import LAST_ID, UNIDENTIFIED, Id, VehicleOut, note, read_vehicle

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

router = APIRouter(prefix="/vehicles/{vehicle_id}", tags=["journey"])


class StepOut(BaseModel):
    """A step of the current station. The last two are empty until it is marked."""

    id: int
    station: int
    description: str
    manual_section: str
    completed_by: str | None
    completed_at: datetime | None


class CompletionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: int = Field(ge=1, le=LAST_ID)


class MoveIn(BaseModel):
    """Where the vehicle must be afterwards, not `next`: pressing twice has one effect.

    A repetition that arrives after somebody else has moved it is a new move. Step 1f
    will tell them apart, with a key for each operation.
    """

    model_config = ConfigDict(extra="forbid")

    status: Destination
    station: Annotated[int, Field(ge=1, le=5)] | None = None

    @model_validator(mode="after")
    def only_assembly_has_a_station_to_choose(self) -> Self:
        if (self.status == "in_assembly") != (self.station is not None):
            raise ValueError("`station` goes with `in_assembly`, and only with it")
        return self


def hold_vehicle(database: Connection, vehicle_id: int) -> VehicleOut:
    """Read the vehicle and make others wait before moving it or marking its steps."""
    database.execute("select from vehicle where id = %s for update", (vehicle_id,))
    return read_vehicle(vehicle_id, database)


def steps_of(database: Connection, vehicle: VehicleOut) -> list[StepOut]:
    """Return the steps of its station, with the marks of this visit only.

    All of them, without a limit: one left out would let the vehicle go on without it.
    No route creates steps, so their number does not depend on who uses the API.
    """
    if vehicle.status != "in_assembly":
        return []
    with database.cursor(row_factory=class_row(StepOut)) as cursor:
        return cursor.execute(
            "select step.id, station, description, manual_section,"
            " completed_by, completed_at"
            " from step left join step_completion"
            " on step_id = step.id and vehicle_id = %s and visit = %s"
            " where station = %s order by step.id",
            (vehicle.id, vehicle.visit, vehicle.station),
        ).fetchall()


@router.get("/steps")
def list_steps(vehicle_id: Id, database: Database) -> list[StepOut]:
    """Return the steps of the current station: none outside assembly."""
    return steps_of(database, read_vehicle(vehicle_id, database))


@router.post("/step-completions", status_code=201)
def complete_step(
    vehicle_id: Id, completion: CompletionIn, database: Database
) -> list[StepOut]:
    """Mark a step and return those of the station."""
    vehicle = hold_vehicle(database, vehicle_id)
    if completion.step_id not in {step.id for step in steps_of(database, vehicle)}:
        raise PlantError("step_not_in_station")
    database.execute(
        "insert into step_completion (vehicle_id, step_id, completed_by)"
        " values (%s, %s, %s)",
        (vehicle.id, completion.step_id, UNIDENTIFIED),
    )
    note(database, vehicle.id, f"complete step {completion.step_id}")
    return steps_of(database, vehicle)


@router.post("/moves")
def move_vehicle(vehicle_id: Id, move: MoveIn, database: Database) -> VehicleOut:
    vehicle = hold_vehicle(database, vehicle_id)
    station = move.station or vehicle.station
    if (move.status, station) == (vehicle.status, vehicle.station):
        return vehicle
    # Before the rule of the steps, the database says if that move exists at all.
    pending = any(step.completed_at is None for step in steps_of(database, vehicle))
    database.execute(
        "update vehicle set status = %s, station = %s where id = %s",
        (move.status, station, vehicle.id),
    )
    if pending and move.status != "in_rework":
        raise PlantError("vehicle_pending_steps")
    note(database, vehicle.id, f"move to {move.status}, station {station}")
    return read_vehicle(vehicle.id, database)

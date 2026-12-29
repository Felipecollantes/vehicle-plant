"""Open and resolve the defects of a vehicle."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from psycopg.rows import class_row, scalar_row
from pydantic import BaseModel, ConfigDict, StringConstraints

from plant.database import Connection, Database
from plant.errors import PlantError
from plant.vehicles import Id, PageIn, note, read_vehicle

# The words of the person: line breaks, also those of Windows, but no other control
# character, and not only blanks. A few rare characters that look blank do pass.
Words = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        max_length=2000,
        pattern=r"^[\r\n\P{Cc}]*[^\p{C}\p{Z}][\r\n\P{Cc}]*$",
    ),
]

router = APIRouter(tags=["defects"])


class DefectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: Words


class DefectOut(BaseModel):
    """`component`, `kind` and `severity` are empty until somebody classifies it."""

    id: int
    vehicle_id: int
    description: str
    component: str | None
    kind: str | None
    severity: str | None
    status: Literal["open", "resolved"]


class DefectPage(BaseModel):
    """`next` is the `before` of the following page, or nothing in the last one."""

    items: list[DefectOut]
    next: int | None


def read_defect(database: Connection, defect_id: int) -> DefectOut:
    """Read the defect and make others wait before changing it."""
    with database.cursor(row_factory=class_row(DefectOut)) as cursor:
        defect = cursor.execute(
            "select id, vehicle_id, description, component, kind, severity, status"
            " from defect where id = %s for update",
            (defect_id,),
        ).fetchone()
    if defect is None:
        raise PlantError("defect_not_found")
    return defect


@router.post("/vehicles/{vehicle_id}/defects", status_code=201)
def open_defect(vehicle_id: Id, new: DefectIn, database: Database) -> DefectOut:
    read_vehicle(vehicle_id, database)
    with database.cursor(row_factory=scalar_row) as cursor:
        (defect_id,) = cursor.execute(
            "insert into defect (vehicle_id, description) values (%s, %s) returning id",
            (vehicle_id, new.description),
        ).fetchall()
    note(database, vehicle_id, f"open defect {defect_id}")
    return read_defect(database, defect_id)


@router.get("/vehicles/{vehicle_id}/defects")
def list_defects(
    vehicle_id: Id, database: Database, page: Annotated[PageIn, Query()]
) -> DefectPage:
    """Return the newest first."""
    read_vehicle(vehicle_id, database)
    with database.cursor(row_factory=class_row(DefectOut)) as cursor:
        # One more than asked says whether there is another page.
        rows = cursor.execute(
            "select id, vehicle_id, description, component, kind, severity, status"
            " from defect where vehicle_id = %s and id < %s order by id desc limit %s",
            (vehicle_id, page.before, page.limit + 1),
        ).fetchall()
    items = rows[: page.limit]
    last = items[-1].id if len(rows) > page.limit else None
    return DefectPage(items=items, next=last)


@router.post("/defects/{defect_id}/resolution")
def resolve_defect(defect_id: Id, database: Database) -> DefectOut:
    """Resolve it. Repeating it is harmless, and no route opens it again."""
    defect = read_defect(database, defect_id)
    if defect.status == "resolved":
        return defect
    database.execute(
        "update defect set status = 'resolved' where id = %s", (defect.id,)
    )
    note(database, defect.vehicle_id, f"resolve defect {defect.id}")
    return read_defect(database, defect.id)

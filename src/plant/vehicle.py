from dataclasses import dataclass, replace
from typing import Literal

LAST_STATION = 5


@dataclass(frozen=True)
class Defect:
    description: str
    status: Literal["open", "resolved"]


@dataclass(frozen=True)
class Vehicle:
    number: str
    station: int
    defects: tuple[Defect, ...] = ()


def has_open_defect(vehicle: Vehicle) -> bool:
    return any(defect.status == "open" for defect in vehicle.defects)


def advance(vehicle: Vehicle) -> Vehicle:
    if has_open_defect(vehicle):
        raise ValueError(f"{vehicle.number}: open defect")
    if vehicle.station >= LAST_STATION:
        raise ValueError(f"{vehicle.number}: already at the last station")
    return replace(vehicle, station=vehicle.station + 1)


def resolve_defect(vehicle: Vehicle, position: int) -> Vehicle:
    if not 0 <= position < len(vehicle.defects):
        raise ValueError(f"{vehicle.number}: no defect at position {position}")
    defects = list(vehicle.defects)
    defects[position] = replace(defects[position], status="resolved")
    return replace(vehicle, defects=tuple(defects))

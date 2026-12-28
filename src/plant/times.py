from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Stay:
    """The minutes, counted from the start of the shift, a vehicle spent in a station."""

    number: str
    station: int
    entered: int
    left: int


def duration(stay: Stay) -> int:
    return stay.left - stay.entered


def total_by_station(stays: Iterable[Stay]) -> dict[int, int]:
    totals: dict[int, int] = {}
    for stay in stays:
        totals[stay.station] = totals.get(stay.station, 0) + duration(stay)
    return dict(sorted(totals.items()))


def average_minutes(stays: Iterable[Stay], station: int) -> float | None:
    minutes = [duration(stay) for stay in stays if stay.station == station]
    if not minutes:
        return None
    return sum(minutes) / len(minutes)


def slowest_station(stays: Iterable[Stay]) -> int | None:
    totals = total_by_station(stays)
    if not totals:
        return None
    return max(totals, key=lambda station: (totals[station], station))


def late_stays(stays: Iterable[Stay], limit: int) -> list[Stay]:
    """Devuelve las estancias que duran más que el límite."""
    return [stay for stay in stays if duration(stay) > limit]


def to_csv(stays: Iterable[Stay], separator: str = ",") -> str:
    lines = [separator.join(["number", "station", "minutes"])]
    for stay in stays:
        fields = [stay.number, str(stay.station), str(duration(stay))]
        lines.append(separator.join(fields))
    return "\n".join(lines)

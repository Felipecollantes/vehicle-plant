from collections.abc import Iterable

from plant.vehicle import LAST_STATION, Vehicle, has_open_defect


def count_by_station(vehicles: Iterable[Vehicle]) -> dict[int, int]:
    """Count the vehicles in each station of the line, including the empty ones."""
    counts = dict.fromkeys(range(1, LAST_STATION + 1), 0)
    for vehicle in vehicles:
        if vehicle.station not in counts:
            raise ValueError(f"{vehicle.number}: no station {vehicle.station}")
        counts[vehicle.station] += 1
    return counts


def busiest_station(vehicles: Iterable[Vehicle]) -> int | None:
    """Return the station with most vehicles; on a tie, the one with lowest number."""
    counts = count_by_station(vehicles)
    if not any(counts.values()):
        return None
    return max(counts, key=lambda station: (counts[station], -station))


def stopped_vehicles(vehicles: Iterable[Vehicle]) -> list[Vehicle]:
    return [vehicle for vehicle in vehicles if has_open_defect(vehicle)]

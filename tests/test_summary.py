import pytest

from plant.summary import busiest_station, count_by_station, stopped_vehicles
from plant.vehicle import Defect, Vehicle, has_open_defect

OPEN = Defect("Loose screw", status="open")
RESOLVED = Defect("Scratch", status="resolved")


def test_vehicle_with_an_open_defect_among_others_has_an_open_defect() -> None:
    assert has_open_defect(Vehicle("V-001", station=1, defects=(RESOLVED, OPEN)))


@pytest.mark.parametrize("defects", [(), (RESOLVED,)])
def test_vehicle_without_open_defects(defects: tuple[Defect, ...]) -> None:
    assert not has_open_defect(Vehicle("V-001", station=1, defects=defects))


def test_count_includes_the_empty_stations() -> None:
    vehicles = [
        Vehicle("V-001", station=1),
        Vehicle("V-002", station=5),
        Vehicle("V-003", station=1),
    ]
    assert count_by_station(vehicles) == {1: 2, 2: 0, 3: 0, 4: 0, 5: 1}


def test_count_without_vehicles_is_zero_in_every_station() -> None:
    assert count_by_station([]) == {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}


@pytest.mark.parametrize("station", [0, 6])
def test_count_rejects_a_station_outside_the_line(station: int) -> None:
    with pytest.raises(ValueError, match="V-009"):
        count_by_station([Vehicle("V-009", station=station)])


def test_busiest_station_has_most_vehicles() -> None:
    vehicles = [
        Vehicle("V-001", station=1),
        Vehicle("V-002", station=3),
        Vehicle("V-003", station=3),
    ]
    assert busiest_station(vehicles) == 3


def test_busiest_station_on_a_tie_is_the_lowest() -> None:
    vehicles = [
        Vehicle("V-001", station=4),
        Vehicle("V-002", station=2),
    ]
    assert busiest_station(vehicles) == 2


def test_busiest_station_without_vehicles_is_none() -> None:
    assert busiest_station([]) is None


def test_stopped_vehicles_keep_the_order_received() -> None:
    first = Vehicle("V-005", station=4, defects=(RESOLVED, OPEN))
    moving = Vehicle("V-002", station=2)
    repaired = Vehicle("V-003", station=2, defects=(RESOLVED,))
    second = Vehicle("V-001", station=1, defects=(OPEN,))
    assert stopped_vehicles([first, moving, repaired, second]) == [first, second]


def test_no_vehicle_is_stopped_without_open_defects() -> None:
    vehicles = [
        Vehicle("V-001", station=1),
        Vehicle("V-002", station=2, defects=(RESOLVED,)),
    ]
    assert stopped_vehicles(vehicles) == []

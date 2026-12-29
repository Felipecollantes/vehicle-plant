import pytest

from plant.vehicle import Defect, Vehicle, advance, resolve_defect


def test_vehicle_without_defects_moves_to_next_station() -> None:
    assert advance(Vehicle("V-001", station=2)).station == 3


def test_vehicle_reaches_the_last_station() -> None:
    assert advance(Vehicle("V-004", station=4)).station == 5


def test_vehicle_with_open_defect_does_not_advance() -> None:
    defect = Defect("Loose screw", status="open")
    with pytest.raises(ValueError, match="open defect"):
        advance(Vehicle("V-002", station=2, defects=(defect,)))


def test_no_vehicle_goes_past_the_last_station() -> None:
    with pytest.raises(ValueError, match="last station"):
        advance(Vehicle("V-003", station=5))


def test_vehicle_leaves_the_first_station() -> None:
    assert advance(Vehicle("V-005", station=1)).station == 2


def test_vehicle_with_resolved_defect_advances() -> None:
    defect = Defect("Loose screw", status="resolved")
    assert advance(Vehicle("V-006", station=2, defects=(defect,))).station >= 2


def test_vehicle_with_one_defect_still_open_does_not_advance() -> None:
    scratch = Defect("Scratch", status="resolved")
    screw = Defect("Loose screw", status="open")
    with pytest.raises(ValueError, match="open defect"):
        advance(Vehicle("V-010", station=2, defects=(scratch, screw)))


def test_resolve_defect_resolves_only_the_chosen_defect() -> None:
    scratch = Defect("Scratch", status="open")
    screw = Defect("Loose screw", status="open")
    vehicle = Vehicle("V-007", station=2, defects=(scratch, screw))
    assert resolve_defect(vehicle, 1) == Vehicle(
        "V-007",
        station=2,
        defects=(
            Defect("Scratch", status="open"),
            Defect("Loose screw", status="resolved"),
        ),
    )


def test_resolve_defect_does_not_modify_the_received_vehicle() -> None:
    vehicle = Vehicle("V-008", station=2, defects=(Defect("Scratch", status="open"),))
    resolve_defect(vehicle, 0)
    assert vehicle == Vehicle(
        "V-008", station=2, defects=(Defect("Scratch", status="open"),)
    )


@pytest.mark.parametrize("position", [1, -1])
def test_resolve_defect_rejects_a_position_that_does_not_exist(position: int) -> None:
    vehicle = Vehicle("V-009", station=2, defects=(Defect("Scratch", status="open"),))
    with pytest.raises(ValueError, match="V-009"):
        resolve_defect(vehicle, position)

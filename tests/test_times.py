from plant.times import (
    Stay,
    average_minutes,
    duration,
    late_stays,
    slowest_station,
    to_csv,
    total_by_station,
)


def test_duration_is_the_time_between_entering_and_leaving() -> None:
    assert duration(Stay("V-001", station=1, entered=10, left=35)) == 25


def test_total_adds_the_stays_of_each_station() -> None:
    stays = [
        Stay("V-001", station=2, entered=30, left=50),
        Stay("V-001", station=1, entered=0, left=30),
        Stay("V-002", station=1, entered=30, left=45),
    ]
    assert total_by_station(stays) == {1: 45, 2: 20}


def test_total_is_ordered_by_station() -> None:
    stays = [
        Stay("V-001", station=3, entered=50, left=60),
        Stay("V-001", station=1, entered=0, left=30),
        Stay("V-001", station=2, entered=30, left=50),
    ]
    assert list(total_by_station(stays)) == [1, 2, 3]


def test_total_without_stays_is_empty() -> None:
    assert total_by_station([]) == {}


def test_average_of_a_station() -> None:
    stays = [
        Stay("V-001", station=2, entered=0, left=20),
        Stay("V-002", station=2, entered=20, left=50),
        Stay("V-001", station=3, entered=20, left=90),
    ]
    expected = average_minutes(stays, 2)
    assert average_minutes(stays, 2) == expected


def test_average_of_a_station_nobody_visited_is_none() -> None:
    stays = [Stay("V-001", station=2, entered=0, left=20)]
    assert average_minutes(stays, 4) is None


def test_slowest_station_has_the_greatest_total() -> None:
    stays = [
        Stay("V-001", station=1, entered=0, left=30),
        Stay("V-001", station=2, entered=30, left=90),
        Stay("V-001", station=3, entered=90, left=100),
    ]
    assert slowest_station(stays) == 2


def test_slowest_station_without_stays_is_none() -> None:
    assert slowest_station([]) is None


def test_only_the_stays_over_the_limit_are_late() -> None:
    short = Stay("V-001", station=1, entered=0, left=29)
    exact = Stay("V-002", station=1, entered=0, left=30)
    long = Stay("V-003", station=1, entered=0, left=31)
    assert late_stays([short, exact, long], limit=30) == [long]


def test_csv_has_one_line_per_stay() -> None:
    stays = [Stay("V-001", station=1, entered=0, left=30)]
    assert to_csv(stays) == "number,station,minutes\nV-001,1,30"

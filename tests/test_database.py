"""Prove the rules the database enforces, against a real PostgreSQL.

Each test creates its own database, applies the migrations and deletes it.
"""

import runpy
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from typing import LiteralString

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from conftest import Connection, connect
from fastapi.testclient import TestClient
from psycopg import errors

type Place = tuple[str, int]

LINE: list[Place] = [
    ("in_assembly", 1),
    ("in_assembly", 2),
    ("in_assembly", 3),
    ("in_assembly", 4),
    ("in_assembly", 5),
]
TESTED: list[Place] = [*LINE, ("in_testing", 5), ("in_inspection", 5)]
# How a vehicle without defects reaches each status.
JOURNEYS: dict[str, list[Place]] = {
    "planned": [],
    "in_assembly": LINE,
    "in_testing": [*LINE, ("in_testing", 5)],
    "in_inspection": TESTED,
    "released": [*TESTED, ("released", 5)],
    "ready_for_sale": [*TESTED, ("released", 5), ("ready_for_sale", 5)],
    "in_rework": [*LINE, ("in_rework", 5)],
    "on_hold": [*TESTED, ("released", 5), ("on_hold", 5)],
    "scrapped": [*LINE, ("in_rework", 5), ("scrapped", 5)],
}


def connect_as_app(address: str) -> Connection:
    """Act as `app` without knowing its password."""
    connection = connect(address)
    connection.execute("set session authorization app")
    return connection


@pytest.fixture
def app(database: str) -> Iterator[Connection]:
    with closing(connect_as_app(database)) as connection:
        yield connection


def new_id(connection: Connection, query: LiteralString, *values: object) -> int:
    row = connection.execute(query, values).fetchone()
    assert row is not None
    assert isinstance(row[0], int)
    return row[0]


def move(connection: Connection, vehicle: int, status: str, station: int) -> None:
    connection.execute(
        "update vehicle set status = %s, station = %s where id = %s",
        (status, station, vehicle),
    )


def vehicle_in(app: Connection, status: str, number: str = "V-001") -> int:
    vehicle = new_id(
        app,
        "insert into vehicle (number, model, manual_version)"
        " values (%s, 'M1', '1.0') returning id",
        number,
    )
    for place in JOURNEYS[status]:
        move(app, vehicle, *place)
    return vehicle


def vehicle_at(app: Connection, station: int) -> int:
    vehicle = vehicle_in(app, "planned")
    for place in LINE[:station]:
        move(app, vehicle, *place)
    return vehicle


def place_of(connection: Connection, vehicle: int) -> tuple[object, ...] | None:
    return connection.execute(
        "select status, station from vehicle where id = %s", (vehicle,)
    ).fetchone()


def open_defect(connection: Connection, vehicle: int) -> int:
    return new_id(
        connection,
        "insert into defect (vehicle_id, description)"
        " values (%s, 'Loose screw') returning id",
        vehicle,
    )


def plant_defect(owner: Connection, vehicle: int) -> None:
    """Leave an open defect where the rules prevent one, to test the next barrier."""
    owner.execute("alter table defect disable trigger guard")
    open_defect(owner, vehicle)
    owner.execute("alter table defect enable trigger guard")


def resolve(connection: Connection, defect: int) -> None:
    connection.execute("update defect set status = 'resolved' where id = %s", (defect,))


def constraint_of(error: pytest.ExceptionInfo[psycopg.Error]) -> str | None:
    return error.value.diag.constraint_name


def wait_until_blocked(owner: Connection, waiting: Connection) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        row = owner.execute(
            "select cardinality(pg_blocking_pids(%s)) > 0", (waiting.info.backend_pid,)
        ).fetchone()
        if row == (True,):
            return
        time.sleep(0.01)
    raise AssertionError("the second person never had to wait")


# Migrations


def test_migrations_fail_clearly_without_their_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="MIGRATION_DATABASE_URL is missing"):
        command.upgrade(Config("alembic.ini"), "head")


def test_only_the_agreed_tables_exist(owner: Connection) -> None:
    tables = owner.execute(
        "select tablename from pg_tables where schemaname = 'public' order by 1"
    ).fetchall()
    assert tables == [
        ("alembic_version",),
        ("audit_log",),
        ("defect",),
        ("step",),
        ("step_completion",),
        ("vehicle",),
    ]


def test_downgrade_removes_everything_and_upgrade_works_again(
    empty_database: str,
) -> None:
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    with closing(connect(empty_database)) as owner:
        left = owner.execute(
            "select relname::text from pg_class"
            " where relnamespace = 'public'::regnamespace and relkind in ('r', 'S')"
            " union all select proname::text from pg_proc"
            " where pronamespace = 'public'::regnamespace"
        ).fetchall()
        temporary = owner.execute(
            "select has_database_privilege('app', current_database(), 'temporary')"
        ).fetchone()
    assert left == [("alembic_version",)]
    assert temporary == (True,)
    command.upgrade(config, "head")


# Statuses


@pytest.mark.parametrize(
    ("status", "station"),
    [("in_assembly", 1), ("released", 0), ("planned", 1)],
)
def test_vehicle_starts_planned_at_station_0(
    owner: Connection, status: str, station: int
) -> None:
    with pytest.raises(errors.CheckViolation) as error:
        owner.execute(
            "insert into vehicle (number, model, manual_version, status, station)"
            " values ('V-001', 'M1', '1.0', %s, %s)",
            (status, station),
        )
    assert constraint_of(error) == "vehicle_initial_state"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("planned", "in_testing"),
        ("planned", "in_inspection"),
        ("planned", "released"),
        ("planned", "ready_for_sale"),
        ("planned", "in_rework"),
        ("planned", "on_hold"),
        ("planned", "scrapped"),
        ("in_assembly", "planned"),
        ("in_assembly", "in_inspection"),
        ("in_assembly", "released"),
        ("in_assembly", "ready_for_sale"),
        ("in_assembly", "on_hold"),
        ("in_assembly", "scrapped"),
        ("in_testing", "planned"),
        ("in_testing", "in_assembly"),
        ("in_testing", "released"),
        ("in_testing", "ready_for_sale"),
        ("in_testing", "on_hold"),
        ("in_testing", "scrapped"),
        ("in_inspection", "planned"),
        ("in_inspection", "in_assembly"),
        ("in_inspection", "in_testing"),
        ("in_inspection", "ready_for_sale"),
        ("in_inspection", "on_hold"),
        ("in_inspection", "scrapped"),
        ("released", "planned"),
        ("released", "in_assembly"),
        ("released", "in_testing"),
        ("released", "in_inspection"),
        ("released", "in_rework"),
        ("released", "scrapped"),
        ("ready_for_sale", "planned"),
        ("ready_for_sale", "in_assembly"),
        ("ready_for_sale", "in_testing"),
        ("ready_for_sale", "in_inspection"),
        ("ready_for_sale", "released"),
        ("ready_for_sale", "in_rework"),
        ("ready_for_sale", "scrapped"),
        ("in_rework", "planned"),
        ("in_rework", "in_testing"),
        ("in_rework", "in_inspection"),
        ("in_rework", "released"),
        ("in_rework", "ready_for_sale"),
        ("in_rework", "on_hold"),
        ("on_hold", "planned"),
        ("on_hold", "in_assembly"),
        ("on_hold", "in_testing"),
        ("on_hold", "released"),
        ("on_hold", "ready_for_sale"),
        ("on_hold", "scrapped"),
        ("scrapped", "planned"),
        ("scrapped", "in_assembly"),
        ("scrapped", "in_testing"),
        ("scrapped", "in_inspection"),
        ("scrapped", "released"),
        ("scrapped", "ready_for_sale"),
        ("scrapped", "in_rework"),
        ("scrapped", "on_hold"),
        ("planned", "sold"),
    ],
)
def test_forbidden_transition(app: Connection, old: str, new: str) -> None:
    vehicle = vehicle_in(app, old)
    before = place_of(app, vehicle)
    with pytest.raises(errors.CheckViolation) as error:
        app.execute("update vehicle set status = %s where id = %s", (new, vehicle))
    assert constraint_of(error) == "vehicle_transition"
    assert place_of(app, vehicle) == before


@pytest.mark.parametrize(
    ("old", "new", "station"),
    [
        ("planned", "in_assembly", 1),
        ("in_assembly", "in_testing", 5),
        ("in_assembly", "in_rework", 5),
        ("in_testing", "in_inspection", 5),
        ("in_testing", "in_rework", 5),
        ("in_inspection", "released", 5),
        ("in_inspection", "in_rework", 5),
        ("released", "ready_for_sale", 5),
        ("released", "on_hold", 5),
        ("ready_for_sale", "on_hold", 5),
        ("on_hold", "in_inspection", 5),
        ("on_hold", "in_rework", 5),
        ("in_rework", "in_assembly", 5),
        ("in_rework", "scrapped", 5),
    ],
)
def test_allowed_transition(app: Connection, old: str, new: str, station: int) -> None:
    vehicle = vehicle_in(app, old)
    move(app, vehicle, new, station)
    assert place_of(app, vehicle) == (new, station)


# Stations


@pytest.mark.parametrize("station", [1, 2, 3, 4])
def test_vehicle_advances_to_the_next_station(app: Connection, station: int) -> None:
    vehicle = vehicle_at(app, station)
    move(app, vehicle, "in_assembly", station + 1)
    assert place_of(app, vehicle) == ("in_assembly", station + 1)


@pytest.mark.parametrize(
    ("station", "status", "target"),
    [
        (0, "in_assembly", 0),
        (0, "in_assembly", 2),
        (1, "in_assembly", 3),
        (2, "in_assembly", 4),
        (3, "in_assembly", 5),
        (3, "in_assembly", 2),
        (5, "in_assembly", 6),
        (1, "in_testing", 1),
        (4, "in_testing", 4),
        (4, "in_testing", 5),
        (3, "in_rework", 4),
    ],
)
def test_no_station_is_skipped(
    app: Connection, station: int, status: str, target: int
) -> None:
    vehicle = vehicle_at(app, station)
    before = place_of(app, vehicle)
    with pytest.raises(errors.CheckViolation) as error:
        move(app, vehicle, status, target)
    assert constraint_of(error) == "vehicle_station"
    assert place_of(app, vehicle) == before


@pytest.mark.parametrize(
    "status",
    [
        "planned",
        "in_testing",
        "in_inspection",
        "released",
        "ready_for_sale",
        "in_rework",
        "on_hold",
        "scrapped",
    ],
)
def test_station_does_not_change_outside_assembly(app: Connection, status: str) -> None:
    vehicle = vehicle_in(app, status)
    with pytest.raises(errors.CheckViolation) as error:
        app.execute("update vehicle set station = 3 where id = %s", (vehicle,))
    assert constraint_of(error) == "vehicle_transition"


@pytest.mark.parametrize("station", [1, 2, 3])
def test_rework_returns_to_the_same_or_an_earlier_station(
    app: Connection, station: int
) -> None:
    vehicle = vehicle_at(app, 3)
    move(app, vehicle, "in_rework", 3)
    move(app, vehicle, "in_assembly", station)
    assert place_of(app, vehicle) == ("in_assembly", station)


@pytest.mark.parametrize("station", [0, 4, 5])
def test_rework_does_not_go_forward(app: Connection, station: int) -> None:
    vehicle = vehicle_at(app, 3)
    move(app, vehicle, "in_rework", 3)
    with pytest.raises(errors.CheckViolation) as error:
        move(app, vehicle, "in_assembly", station)
    assert constraint_of(error) == "vehicle_station"


# Open defects


@pytest.mark.parametrize(
    ("old", "new", "station"),
    [
        ("planned", "in_assembly", 1),
        ("in_assembly", "in_testing", 5),
        ("in_testing", "in_inspection", 5),
        ("in_inspection", "released", 5),
        ("in_rework", "in_assembly", 5),
        ("on_hold", "in_inspection", 5),
    ],
)
def test_open_defect_stops_the_vehicle(
    app: Connection, old: str, new: str, station: int
) -> None:
    vehicle = vehicle_in(app, old)
    open_defect(app, vehicle)
    with pytest.raises(errors.CheckViolation) as error:
        move(app, vehicle, new, station)
    assert constraint_of(error) == "vehicle_open_defects"


def test_open_defect_stops_the_vehicle_between_stations(app: Connection) -> None:
    vehicle = vehicle_at(app, 2)
    open_defect(app, vehicle)
    with pytest.raises(errors.CheckViolation) as error:
        move(app, vehicle, "in_assembly", 3)
    assert constraint_of(error) == "vehicle_open_defects"


def test_released_vehicle_with_open_defect_is_not_sold(
    app: Connection, owner: Connection
) -> None:
    vehicle = vehicle_in(app, "released")
    plant_defect(owner, vehicle)
    with pytest.raises(errors.CheckViolation) as error:
        move(app, vehicle, "ready_for_sale", 5)
    assert constraint_of(error) == "vehicle_open_defects"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("in_assembly", "in_rework"),
        ("in_testing", "in_rework"),
        ("in_inspection", "in_rework"),
        ("on_hold", "in_rework"),
        ("in_rework", "scrapped"),
    ],
)
def test_open_defect_allows_rework_and_scrap(
    app: Connection, old: str, new: str
) -> None:
    vehicle = vehicle_in(app, old)
    open_defect(app, vehicle)
    move(app, vehicle, new, 5)
    assert place_of(app, vehicle) == (new, 5)


@pytest.mark.parametrize("old", ["released", "ready_for_sale"])
def test_open_defect_allows_hold(app: Connection, owner: Connection, old: str) -> None:
    vehicle = vehicle_in(app, old)
    plant_defect(owner, vehicle)
    move(app, vehicle, "on_hold", 5)
    assert place_of(app, vehicle) == ("on_hold", 5)


def test_one_open_defect_among_resolved_ones_stops_the_vehicle(app: Connection) -> None:
    vehicle = vehicle_at(app, 2)
    first, _still_open, last = (open_defect(app, vehicle) for _ in range(3))
    resolve(app, first)
    resolve(app, last)
    with pytest.raises(errors.CheckViolation) as error:
        move(app, vehicle, "in_assembly", 3)
    assert constraint_of(error) == "vehicle_open_defects"


def test_vehicle_advances_when_every_defect_is_resolved(app: Connection) -> None:
    vehicle = vehicle_at(app, 2)
    for defect in [open_defect(app, vehicle), open_defect(app, vehicle)]:
        resolve(app, defect)
    move(app, vehicle, "in_assembly", 3)
    assert place_of(app, vehicle) == ("in_assembly", 3)


def test_defect_of_another_vehicle_does_not_stop_this_one(app: Connection) -> None:
    vehicle = vehicle_at(app, 2)
    open_defect(app, vehicle_in(app, "in_assembly", number="V-002"))
    move(app, vehicle, "in_assembly", 3)
    assert place_of(app, vehicle) == ("in_assembly", 3)


@pytest.mark.parametrize("status", ["released", "ready_for_sale", "scrapped"])
def test_no_defect_is_opened_on_a_closed_vehicle(app: Connection, status: str) -> None:
    vehicle = vehicle_in(app, status)
    with pytest.raises(errors.CheckViolation) as error:
        open_defect(app, vehicle)
    assert constraint_of(error) == "defect_vehicle_closed"


@pytest.mark.parametrize("status", ["released", "ready_for_sale", "scrapped"])
def test_no_defect_is_reopened_on_a_closed_vehicle(
    app: Connection, status: str
) -> None:
    vehicle = vehicle_in(app, "planned")
    defect = open_defect(app, vehicle)
    resolve(app, defect)
    for place in JOURNEYS[status]:
        move(app, vehicle, *place)
    with pytest.raises(errors.CheckViolation) as error:
        app.execute("update defect set status = 'open' where id = %s", (defect,))
    assert constraint_of(error) == "defect_vehicle_closed"


def test_open_defect_of_a_scrapped_vehicle_can_be_resolved(app: Connection) -> None:
    vehicle = vehicle_in(app, "in_rework")
    defect = open_defect(app, vehicle)
    move(app, vehicle, "scrapped", 5)
    app.execute("update defect set component = 'door' where id = %s", (defect,))
    resolve(app, defect)
    row = app.execute("select component, status from defect").fetchone()
    assert row == ("door", "resolved")


def test_defect_does_not_move_to_another_vehicle(
    app: Connection, owner: Connection
) -> None:
    defect = open_defect(app, vehicle_at(app, 2))
    other = vehicle_in(app, "in_assembly", number="V-002")
    with pytest.raises(errors.CheckViolation) as error:
        owner.execute(
            "update defect set vehicle_id = %s where id = %s", (other, defect)
        )
    assert constraint_of(error) == "defect_vehicle_fixed"


@pytest.mark.parametrize(
    ("description", "status", "constraint"),
    [
        ("", "open", "defect_description_check"),
        ("Loose screw", "closed", "defect_status_check"),
    ],
)
def test_invalid_defect_is_rejected(
    owner: Connection, description: str, status: str, constraint: str
) -> None:
    vehicle = vehicle_in(owner, "planned")
    with pytest.raises(errors.CheckViolation) as error:
        owner.execute(
            "insert into defect (vehicle_id, description, status) values (%s, %s, %s)",
            (vehicle, description, status),
        )
    assert constraint_of(error) == constraint


def test_app_cannot_report_a_defect_without_words(app: Connection) -> None:
    vehicle = vehicle_in(app, "planned")
    with pytest.raises(errors.CheckViolation) as error:
        app.execute(
            "insert into defect (vehicle_id, description) values (%s, '')", (vehicle,)
        )
    assert constraint_of(error) == "defect_description_check"


def test_two_vehicles_do_not_share_a_number(app: Connection) -> None:
    vehicle_in(app, "planned", number="V-001")
    with pytest.raises(errors.UniqueViolation) as error:
        vehicle_in(app, "planned", number="V-001")
    assert constraint_of(error) == "vehicle_number_key"


@pytest.mark.parametrize("station", [0, 6])
def test_step_belongs_to_a_real_station(owner: Connection, station: int) -> None:
    with pytest.raises(errors.CheckViolation) as error:
        owner.execute(
            "insert into step (station, description, manual_section)"
            " values (%s, 'Fit the door', 'M2 §3.4')",
            (station,),
        )
    assert constraint_of(error) == "step_station_check"


@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        (
            "insert into defect (vehicle_id, description) values (0, 'Loose screw')",
            "defect_vehicle_id_fkey",
        ),
        (
            (
                "insert into audit_log (vehicle_id, actor, action)"
                " values (0, 'operator-1', 'advance')"
            ),
            "audit_log_vehicle_id_fkey",
        ),
        (
            (
                "insert into step_completion (vehicle_id, step_id, completed_by)"
                " select 0, id, 'operator-1' from step"
            ),
            "step_completion_vehicle_id_fkey",
        ),
        (
            (
                "insert into step_completion (vehicle_id, step_id, completed_by)"
                " select id, 0, 'operator-1' from vehicle"
            ),
            "step_completion_step_id_fkey",
        ),
    ],
)
def test_nothing_refers_to_a_vehicle_or_step_that_does_not_exist(
    app: Connection, owner: Connection, statement: LiteralString, constraint: str
) -> None:
    vehicle_in(app, "planned")
    owner.execute(
        "insert into step (station, description, manual_section)"
        " values (1, 'Fit the door', 'M2 §3.4')"
    )
    with pytest.raises(errors.ForeignKeyViolation) as error:
        app.execute(statement)
    assert constraint_of(error) == constraint


def visits_of(connection: Connection, vehicle: int) -> list[tuple[object, ...]]:
    return connection.execute(
        "select step_id, visit from step_completion where vehicle_id = %s order by id",
        (vehicle,),
    ).fetchall()


def mark(connection: Connection, vehicle: int, step: int) -> None:
    connection.execute(
        "insert into step_completion (vehicle_id, step_id, completed_by)"
        " values (%s, %s, 'operator-1')",
        (vehicle, step),
    )


def test_each_entry_to_a_station_is_another_visit(app: Connection) -> None:
    vehicle = vehicle_in(app, "planned")
    seen = []
    for place in [*LINE[:2], ("in_rework", 2), ("in_assembly", 2), *TESTED[2:]]:
        move(app, vehicle, *place)
        seen.append(
            new_id(app, "select visit::bigint from vehicle where id = %s", vehicle)
        )
    # Neither rework, nor the bench, nor quality are a visit to a station.
    assert seen == [1, 2, 2, 3, 4, 5, 6, 6, 6]


def test_a_step_is_marked_once_in_each_visit(app: Connection) -> None:
    vehicle = vehicle_at(app, 1)
    mark(app, vehicle, 1)
    with pytest.raises(errors.UniqueViolation) as error:
        mark(app, vehicle, 1)
    assert constraint_of(error) == "step_completion_once"
    mark(app, vehicle, 2)
    move(app, vehicle, "in_rework", 1)
    move(app, vehicle, "in_assembly", 1)
    mark(app, vehicle, 1)
    assert visits_of(app, vehicle) == [(1, 1), (2, 1), (1, 2)]


def test_a_defect_does_not_start_another_visit(app: Connection) -> None:
    vehicle = vehicle_at(app, 1)
    mark(app, vehicle, 1)
    open_defect(app, vehicle)
    # The new mark would be accepted if the vehicle were in another visit.
    with pytest.raises(errors.UniqueViolation) as error:
        mark(app, vehicle, 1)
    assert constraint_of(error) == "step_completion_once"


def test_a_mark_does_not_take_the_visit_of_another_vehicle(app: Connection) -> None:
    vehicle_in(app, "in_testing", number="V-002")
    vehicle = vehicle_at(app, 1)
    mark(app, vehicle, 1)
    assert visits_of(app, vehicle) == [(1, 1)]


def test_the_marks_from_before_the_visits_are_kept(empty_database: str) -> None:
    configuration = Config("alembic.ini")
    command.upgrade(configuration, "0005")
    with closing(connect(empty_database)) as owner:
        vehicle = vehicle_at(owner, 1)
        owner.execute(
            "insert into step (station, description, manual_section)"
            " values (1, 'Fit the door', 'M2 §3.4')"
        )
        mark(owner, vehicle, 1)
        command.upgrade(configuration, "0006")
        assert visits_of(owner, vehicle) == [(1, 0)]


def test_every_station_has_steps(owner: Connection) -> None:
    stations = owner.execute("select station, count(*) from step group by 1 order by 1")
    assert stations.fetchall() == [(station, 2) for station in range(1, 6)]


def test_going_back_only_removes_its_own_steps(owner: Connection) -> None:
    owner.execute(
        "insert into step (station, description, manual_section)"
        " values (1, 'Montar los frenos', 'M1 §2.2'), (2, 'Montar los frenos', 'M9')"
    )
    command.downgrade(Config("alembic.ini"), "0006")
    left = owner.execute("select station, manual_section from step order by station")
    assert left.fetchall() == [(1, "M1 §2.2"), (2, "M9")]


def test_going_back_does_not_lose_the_marks(app: Connection) -> None:
    vehicle = vehicle_at(app, 1)
    mark(app, vehicle, 1)
    with pytest.raises(Exception, match="step_completion_step_id_fkey"):
        command.downgrade(Config("alembic.ini"), "0006")
    assert visits_of(app, vehicle) == [(1, 1)]


# A temporary table hides the real one, so the guards must name the schema.


def test_temporary_table_does_not_hide_the_open_defects(
    app: Connection, owner: Connection
) -> None:
    vehicle = vehicle_at(app, 2)
    open_defect(app, vehicle)
    owner.execute("create temporary table defect (like public.defect)")
    with pytest.raises(errors.CheckViolation) as error:
        move(owner, vehicle, "in_assembly", 3)
    assert constraint_of(error) == "vehicle_open_defects"


def test_temporary_table_does_not_hide_the_visit(
    app: Connection, owner: Connection
) -> None:
    vehicle = vehicle_at(app, 2)
    owner.execute("create temporary table vehicle (like public.vehicle)")
    mark(owner, vehicle, 3)
    assert visits_of(owner, vehicle) == [(3, 2)]


def test_temporary_table_does_not_hide_the_closed_vehicle(
    app: Connection, owner: Connection
) -> None:
    vehicle = vehicle_in(app, "released")
    owner.execute("create temporary table vehicle (like public.vehicle)")
    with pytest.raises(errors.CheckViolation) as error:
        open_defect(owner, vehicle)
    assert constraint_of(error) == "defect_vehicle_closed"


# Two people at once


def test_advance_waits_for_the_defect_being_opened_and_is_rejected(
    database: str, app: Connection, owner: Connection
) -> None:
    vehicle = vehicle_at(app, 2)
    with closing(connect_as_app(database)) as other, ThreadPoolExecutor() as pool:
        with app.transaction():
            open_defect(app, vehicle)
            advance = pool.submit(move, other, vehicle, "in_assembly", 3)
            wait_until_blocked(owner, other)
        with pytest.raises(errors.CheckViolation) as error:
            advance.result(timeout=10)
    assert constraint_of(error) == "vehicle_open_defects"
    assert place_of(app, vehicle) == ("in_assembly", 2)


def test_defect_waits_for_the_release_in_progress_and_is_rejected(
    database: str, app: Connection, owner: Connection
) -> None:
    vehicle = vehicle_in(app, "in_inspection")
    with closing(connect_as_app(database)) as other, ThreadPoolExecutor() as pool:
        with app.transaction():
            move(app, vehicle, "released", 5)
            defect = pool.submit(open_defect, other, vehicle)
            wait_until_blocked(owner, other)
        with pytest.raises(errors.CheckViolation) as error:
            defect.result(timeout=10)
    assert constraint_of(error) == "defect_vehicle_closed"


@pytest.mark.parametrize(
    "level",
    [
        psycopg.IsolationLevel.REPEATABLE_READ,
        psycopg.IsolationLevel.SERIALIZABLE,
    ],
)
def test_advance_with_an_old_view_of_the_data_is_rejected(
    database: str, app: Connection, level: psycopg.IsolationLevel
) -> None:
    vehicle = vehicle_at(app, 2)
    with closing(connect_as_app(database)) as other:
        other.isolation_level = level
        other.autocommit = False
        assert place_of(other, vehicle) == ("in_assembly", 2)
        open_defect(app, vehicle)
        with pytest.raises(errors.SerializationFailure):
            move(other, vehicle, "in_assembly", 3)
    assert place_of(app, vehicle) == ("in_assembly", 2)


# Permissions of `app`


def permissions_of_app(
    owner: Connection,
) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    """Return what `app` can do with whole tables, and with some columns only."""
    by_table = owner.execute(
        "select relname::text, privilege_type::text"
        " from pg_class, aclexplode(relacl)"
        " where relnamespace = 'public'::regnamespace"
        " and grantee in (0, 'app'::regrole)"
        " order by 1, 2"
    ).fetchall()
    by_column = owner.execute(
        "select relname::text, privilege_type::text,"
        " string_agg(attname, ', ' order by attname)"
        " from pg_attribute join pg_class on pg_class.oid = attrelid,"
        " aclexplode(attacl)"
        " where relnamespace = 'public'::regnamespace"
        " and grantee in (0, 'app'::regrole)"
        " group by 1, 2 order by 1, 2"
    ).fetchall()
    return by_table, by_column


def test_app_has_exactly_the_agreed_permissions(owner: Connection) -> None:
    by_table, by_column = permissions_of_app(owner)
    assert by_table == [
        ("audit_log", "SELECT"),
        ("defect", "SELECT"),
        ("step", "SELECT"),
        ("step_completion", "SELECT"),
        ("vehicle", "SELECT"),
    ]
    assert by_column == [
        ("audit_log", "INSERT", "action, actor, vehicle_id"),
        (
            "defect",
            "INSERT",
            "component, description, kind, photo, severity, vehicle_id",
        ),
        ("defect", "UPDATE", "component, kind, photo, severity, status"),
        ("step_completion", "INSERT", "completed_by, step_id, vehicle_id"),
        ("vehicle", "INSERT", "manual_version, model, number"),
        ("vehicle", "UPDATE", "station, status"),
    ]


def test_downgrade_of_the_permissions_leaves_app_without_any(owner: Connection) -> None:
    command.downgrade(Config("alembic.ini"), "0002")
    assert permissions_of_app(owner) == ([], [])


def test_going_back_returns_the_permissions_app_had(empty_database: str) -> None:
    configuration = Config("alembic.ini")
    with closing(connect(empty_database)) as owner:
        command.upgrade(configuration, "0004")
        before = permissions_of_app(owner)
        command.upgrade(configuration, "0005")
        assert permissions_of_app(owner) != before
        command.downgrade(configuration, "0004")
        assert permissions_of_app(owner) == before


def test_only_what_is_filled_in_later_can_be_empty(owner: Connection) -> None:
    # The guards compare values, and an empty one is neither equal nor different.
    can_be_empty = owner.execute(
        "select table_name::text, column_name::text from information_schema.columns"
        " where table_schema = 'public' and is_nullable = 'YES' order by 1, 2"
    ).fetchall()
    assert can_be_empty == [
        ("defect", "component"),
        ("defect", "kind"),
        ("defect", "photo"),
        ("defect", "severity"),
    ]


def test_the_database_numbers_every_row(owner: Connection) -> None:
    tables = owner.execute(
        "select relname::text, coalesce(indisprimary, false), attidentity::text"
        " from pg_class"
        " left join pg_attribute on attrelid = pg_class.oid and attname = 'id'"
        " left join pg_index on indrelid = pg_class.oid and indkey::text = attnum::text"
        " where relkind = 'r' and relnamespace = 'public'::regnamespace"
        " and relname <> 'alembic_version' order by 1"
    ).fetchall()
    # "a": always. Only who may insert the column `id` can choose it, and `app` may not.
    assert tables == [
        (table, True, "a")
        for table in ("audit_log", "defect", "step", "step_completion", "vehicle")
    ]


def test_app_owns_nothing_and_has_no_special_powers(owner: Connection) -> None:
    owned = owner.execute(
        "select classid::regclass::text, objid from pg_shdepend"
        " where refobjid = 'app'::regrole and deptype = 'o' and dbid in"
        " (0, (select oid from pg_database where datname = current_database()))"
    ).fetchall()
    assert owned == []
    powers = owner.execute(
        "select rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication,"
        " rolbypassrls, exists (select from pg_auth_members where member = pg_roles.oid)"
        " from pg_roles where rolname = 'app'"
    ).fetchone()
    assert powers == (True, False, False, False, False, False, False)


def test_app_marks_steps_and_writes_the_log(app: Connection, owner: Connection) -> None:
    vehicle = vehicle_at(app, 1)
    owner.execute(
        "insert into step (station, description, manual_section)"
        " values (1, 'Fit the door', 'M2 §3.4')"
    )
    app.execute(
        "insert into step_completion (vehicle_id, step_id, completed_by)"
        " select %s, id, 'operator-1' from step where description = 'Fit the door'",
        (vehicle,),
    )
    app.execute(
        "insert into audit_log (vehicle_id, actor, action)"
        " values (%s, 'operator-1', 'advance')",
        (vehicle,),
    )
    marked = app.execute(
        "select completed_by, completed_at is not null from step_completion"
    ).fetchall()
    logged = app.execute(
        "select actor, action, happened_at is not null from audit_log"
    ).fetchall()
    assert marked == [("operator-1", True)]
    assert logged == [("operator-1", "advance", True)]


@pytest.mark.parametrize(
    "statement",
    [
        "delete from vehicle",
        (
            "insert into vehicle (id, number, model, manual_version)"
            " overriding system value values (9, 'V-009', 'M1', '1.0')"
        ),
        (
            "insert into defect (id, vehicle_id, description)"
            " overriding system value values (9, 1, 'Loose screw')"
        ),
        "update defect set id = default",
        "update vehicle set number = 'V-999'",
        "update defect set description = 'nothing'",
        "update defect set vehicle_id = 0",
        "truncate vehicle cascade",
        "delete from defect",
        "truncate defect",
        (
            "insert into audit_log (vehicle_id, actor, action, happened_at)"
            " values (1, 'operator-1', 'advance', '2020-01-01')"
        ),
        (
            "insert into step_completion (vehicle_id, step_id, completed_by, completed_at)"
            " values (1, 1, 'operator-1', '2020-01-01')"
        ),
        "update audit_log set actor = 'nobody'",
        "delete from audit_log",
        "truncate audit_log",
        "update vehicle set visit = 9",
        (
            "insert into step_completion (vehicle_id, step_id, completed_by, visit)"
            " values (1, 1, 'nobody', 9)"
        ),
        "update step_completion set completed_by = 'nobody'",
        "delete from step_completion",
        "truncate step_completion",
        "insert into step (station, description, manual_section) values (1, 'a', 'b')",
        "update step set station = 2",
        "delete from step",
        "truncate step cascade",
        "select version_num from alembic_version",
        "update alembic_version set version_num = '0001'",
        "drop table defect",
        "alter table vehicle disable trigger guard",
        "alter table defect disable trigger guard",
        "drop trigger guard on vehicle",
        "create trigger other before update on vehicle execute function guard_vehicle()",
        "create function other() returns int language sql as 'select 1'",
        "set session_replication_role = replica",
        "create table other (id int)",
        "create temporary table defect (id int)",
        "create schema other",
        "create role other",
        "create database other",
    ],
)
def test_app_is_denied(app: Connection, statement: LiteralString) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        app.execute(statement)


def test_the_steps_are_timed_with_vehicles_that_have_them(
    owner: Connection, client: TestClient
) -> None:
    runpy.run_path("performance/load.py")["load"](owner, 2_000)
    query = runpy.run_path("performance/api.py")["WITH_STEPS"]
    vehicles = owner.execute(query).fetchall()
    assert vehicles
    for (vehicle,) in vehicles:
        assert client.get(f"/api/vehicles/{vehicle}/steps").json()


def test_the_invented_plant_obeys_the_rules(owner: Connection) -> None:
    load = runpy.run_path("performance/load.py")["load"]
    # An interrupted load leaves no rows, but it has used up numbers.
    with owner.transaction(force_rollback=True):
        vehicle_in(owner, "planned")
    load(owner, 20_000)
    places = owner.execute("select distinct status, station from vehicle").fetchall()
    assert set(places) == {
        ("planned", 0),
        *TESTED,
        *(("in_rework", station) for station in range(1, 6)),
        ("released", 5),
        ("ready_for_sale", 5),
        ("on_hold", 5),
        ("scrapped", 5),
    }
    with_open_defects = owner.execute(
        "select distinct vehicle.status from vehicle"
        " join defect on vehicle_id = vehicle.id where defect.status = 'open'"
        " order by 1"
    ).fetchall()
    assert [status for (status,) in with_open_defects] == [
        "in_assembly",
        "in_inspection",
        "in_rework",
        "in_testing",
        "on_hold",
        "scrapped",
    ]
    strays = "select from audit_log full join vehicle on vehicle_id = vehicle.id"
    assert not owner.execute(
        f"{strays} where vehicle.id is null or vehicle_id is null"
    ).fetchall()
    # The guards were off only while loading.
    stopped = new_id(
        owner,
        "select vehicle.id from vehicle join defect on vehicle_id = vehicle.id"
        " where vehicle.status = 'in_testing' and defect.status = 'open' limit 1",
    )
    with pytest.raises(errors.CheckViolation) as error:
        move(owner, stopped, "in_inspection", 5)
    assert constraint_of(error) == "vehicle_open_defects"
    with pytest.raises(SystemExit, match="nothing was loaded"):
        load(owner, 1)


def test_stopped_vehicles_are_counted_once_and_without_the_scrapped(
    app: Connection,
) -> None:
    with_two_defects = vehicle_in(app, "planned", "V-001")
    move(app, with_two_defects, "in_assembly", 1)
    open_defect(app, with_two_defects)
    open_defect(app, with_two_defects)
    open_defect(app, vehicle_in(app, "in_testing", "V-002"))
    resolved = open_defect(app, vehicle_in(app, "in_assembly", "V-003"))
    resolve(app, resolved)
    scrapped = vehicle_in(app, "in_rework", "V-004")
    open_defect(app, scrapped)
    move(app, scrapped, "scrapped", 5)
    vehicle_in(app, "on_hold", "V-005")
    open_defect(app, vehicle_in(app, "on_hold", "V-006"))
    queries = runpy.run_path("performance/measure.py")["QUERIES"]
    stopped = app.execute(queries["Stopped vehicles by station"]).fetchall()
    assert stopped == [(1, 1), (5, 2)]


def test_postgresql_chooses_the_indexes(owner: Connection) -> None:
    runpy.run_path("performance/load.py")["load"](owner, 50_000)
    queries = runpy.run_path("performance/measure.py")["QUERIES"]
    expected = {
        "Stopped vehicles by station": ["defect_open", "vehicle_unfinished"],
        "History of a vehicle": ["audit_log_vehicle"],
        "Defects of a vehicle": ["defect_vehicle"],
    }
    for name, indexes in expected.items():
        rows = owner.execute(f"explain {queries[name]}".encode(), {"vehicle": 5})
        plan = "\n".join(str(line) for (line,) in rows)
        assert [index for index in indexes if index in plan] == indexes, plan
        assert "Seq Scan" not in plan


def test_advancing_does_not_read_the_whole_table_of_defects(owner: Connection) -> None:
    runpy.run_path("performance/load.py")["load"](owner, 20_000)
    vehicle = new_id(
        owner,
        "select id from vehicle where status = 'in_assembly' and station = 1"
        " and mod(id, 5) <> 0 limit 1",
    )
    whole_reads: LiteralString = (
        "select seq_scan from pg_stat_xact_user_tables where relname = 'defect'"
    )
    with owner.transaction():
        before = new_id(owner, whole_reads)
        move(owner, vehicle, "in_assembly", 2)
        assert new_id(owner, whole_reads) == before

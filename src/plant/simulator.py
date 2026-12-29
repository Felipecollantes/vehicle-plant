"""Take vehicles through the whole plant as a person would: only through the API.

README.md says how to launch it.
"""

import argparse
import json
import sys
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from typing import NamedTuple
from urllib.parse import urlsplit

from pydantic import BaseModel, TypeAdapter, ValidationError

# Longer than the limit of the API, 15, so that its own answer arrives first.
SECONDS_PER_CALL = 20
VEHICLES = 20
# One of every three has a defect that is repaired: the seed says with which it starts.
VEHICLES_PER_DEFECT = 3
OPEN_DEFECTS = "vehicle_open_defects"
# In Spanish: they are seen on the screens.
DEFECTS = [
    "Arañazo en la puerta delantera izquierda",
    "Ruido al frenar",
    "El salpicadero no se enciende",
    "Uno de los asientos se mueve",
    "Entra agua por el parabrisas",
]

type Body = dict[str, object]


class Place(NamedTuple):
    status: str
    station: int


STATIONS = [Place("in_assembly", station) for station in range(1, 6)]
# After these two, the plant accepts no defect.
CHECKS = [Place("in_testing", 5), Place("in_inspection", 5)]
ROUTE = [*STATIONS, *CHECKS, Place("released", 5), Place("ready_for_sale", 5)]


# What it reads of each answer. Not the classes of the API: a change there must fail here.
class Vehicle(BaseModel):
    id: int
    status: str
    station: int


class Step(BaseModel):
    id: int
    completed_at: datetime | None


class Defect(BaseModel):
    id: int


class Problem(BaseModel):
    code: str


class Plan(NamedTuple):
    """What will happen to a vehicle. `found` and `back` are positions in `ROUTE`."""

    number: str
    has_defect: bool
    found: int
    back: int
    defect: str


class Summary(NamedTuple):
    """`reason` is the code with which the API refused to advance `stopped`."""

    finished: list[str]
    stopped: str
    place: Place
    reason: str
    defect: str


class UnexpectedAnswerError(Exception):
    """The API did not do what it should: the simulator stops here."""


class Api:
    def __init__(self, connection: HTTPConnection) -> None:
        self.connection = connection

    def ask[Shape](
        self, call: str, status: int, shape: type[Shape], body: Body | None = None
    ) -> Shape:
        """Make a call, like `GET /api/vehicles`, and read the answer it must have."""
        method, path = call.split()
        try:
            self.connection.request(
                method,
                path,
                body=json.dumps(body) if body else None,
                headers={"Content-Type": "application/json"} if body else {},
            )
            answer = self.connection.getresponse()
            text = answer.read()
        except (OSError, HTTPException) as error:
            raise UnexpectedAnswerError(f"{call}: no answer: {error!r}") from error
        if answer.status != status:
            raise UnexpectedAnswerError(
                f"{call}: expected {status}, got {answer.status}: {text!r}"
            )
        try:
            return TypeAdapter(shape).validate_json(text, strict=True)
        except ValidationError as error:
            raise UnexpectedAnswerError(f"{call}: {error}") from error

    def create(self, number: str) -> str:
        """Create a vehicle and return its address."""
        new: Body = {"number": number, "model": "M1", "manual_version": "1.0"}
        vehicle = self.ask("POST /api/vehicles", 201, Vehicle, new)
        return f"/api/vehicles/{vehicle.id}"

    def move(self, vehicle: str, place: Place) -> None:
        call = f"POST {vehicle}/moves"
        check_place(call, self.ask(call, 200, Vehicle, destination(place)), place)

    def travel(self, vehicle: str, places: list[Place]) -> None:
        """Take it to each place and mark the steps that wait there."""
        for place in places:
            self.move(vehicle, place)
            for step in self.ask(f"GET {vehicle}/steps", 200, list[Step]):
                if step.completed_at is None:
                    mark: Body = {"step_id": step.id}
                    self.ask(f"POST {vehicle}/step-completions", 201, list[Step], mark)

    def open_defect(self, vehicle: str, words: str) -> str:
        """Open a defect and return its address."""
        call = f"POST {vehicle}/defects"
        defect = self.ask(call, 201, Defect, {"description": words})
        return f"/api/defects/{defect.id}"

    def repair(self, vehicle: str, defect: str, station: int) -> None:
        self.move(vehicle, Place("in_rework", station))
        # If it were still open, the next move would be refused.
        self.ask(f"POST {defect}/resolution", 200, Defect)

    def try_to_advance(self, vehicle: str, place: Place) -> str:
        """Prove that the API refuses because of the open defect, and return the code."""
        call = f"POST {vehicle}/moves"
        code = self.ask(call, 409, Problem, destination(place)).code
        if code != OPEN_DEFECTS:
            raise UnexpectedAnswerError(f"{call}: expected {OPEN_DEFECTS}, got {code}")
        return code

    def verify(self, vehicle: str, place: Place) -> None:
        """Read the vehicle again: it must be in that place."""
        call = f"GET {vehicle}"
        check_place(call, self.ask(call, 200, Vehicle), place)


def check_place(call: str, found: Vehicle, place: Place) -> None:
    if (found.status, found.station) != place:
        raise UnexpectedAnswerError(f"{call}: expected {place}, got {found}")


def destination(place: Place) -> Body:
    """Only in assembly the person chooses the station."""
    return place._asdict() if place in STATIONS else {"status": place.status}


def draw(options: int, *moment: object) -> int:
    """Return a number below `options`: always the same one for the same moment."""
    return int.from_bytes(sha256(repr(moment).encode()).digest()) % options


def make_plan(seed: int, position: int, prefix: str) -> Plan:
    first = draw(VEHICLES_PER_DEFECT, seed, "first with a defect")
    found = draw(len(STATIONS + CHECKS), seed, position, "found")
    return Plan(
        number=f"{prefix}-{position + 1:03}",
        has_defect=(position + first) % VEHICLES_PER_DEFECT == 0,
        found=found,
        # Rework returns it to the same station or to an earlier one.
        back=draw(min(found + 1, len(STATIONS)), seed, position, "back"),
        defect=DEFECTS[draw(len(DEFECTS), seed, position, "defect")],
    )


def finish(api: Api, plan: Plan) -> None:
    """Take the vehicle to the end, with a repair on the way if it has a defect."""
    vehicle = api.create(plan.number)
    pending = ROUTE
    if plan.has_defect:
        api.travel(vehicle, ROUTE[: plan.found + 1])
        defect = api.open_defect(vehicle, plan.defect)
        api.repair(vehicle, defect, ROUTE[plan.found].station)
        pending = ROUTE[plan.back :]
    api.travel(vehicle, pending)
    api.verify(vehicle, ROUTE[-1])


def stop(api: Api, plan: Plan) -> str:
    """Leave the vehicle with an open defect, and return why it does not advance."""
    vehicle = api.create(plan.number)
    api.travel(vehicle, ROUTE[: plan.found + 1])
    api.open_defect(vehicle, plan.defect)
    reason = api.try_to_advance(vehicle, ROUTE[plan.found + 1])
    api.verify(vehicle, ROUTE[plan.found])
    return reason


def simulate(server: str, seed: int, vehicles: int, prefix: str) -> Summary:
    """Stop one vehicle and take the rest to the end. `server`: `localhost:8000`."""
    plans = [make_plan(seed, position, prefix) for position in range(vehicles)]
    stopped = plans.pop(draw(vehicles, seed, "stopped"))
    with closing(HTTPConnection(server, timeout=SECONDS_PER_CALL)) as connection:
        api = Api(connection)
        # The first one, to prove that it does not stop the rest.
        reason = stop(api, stopped)
        for plan in plans:
            finish(api, plan)
    return Summary(
        finished=[plan.number for plan in plans],
        stopped=stopped.number,
        place=ROUTE[stopped.found],
        reason=reason,
        defect=stopped.defect,
    )


def read_server(address: str) -> str:
    wrong = argparse.ArgumentTypeError("write it like http://localhost:8000")
    parts = urlsplit(address)
    if parts.scheme != "http" or not parts.hostname or parts.path.strip("/"):
        raise wrong
    try:
        port = 80 if parts.port is None else parts.port
        # It connects later, but rejects now a name that cannot exist.
        HTTPConnection(parts.hostname, port)
    except ValueError, HTTPException:
        raise wrong from None
    return f"{parts.hostname}:{port}"


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m plant.simulator")
    parser.add_argument("address", type=read_server, help="http://localhost:8000")
    parser.add_argument("seed", type=int, help="the same one repeats the decisions")
    parser.add_argument("--prefix", default="SIM", help="of the vehicle numbers")
    chosen = parser.parse_args()
    try:
        summary = simulate(chosen.address, chosen.seed, VEHICLES, chosen.prefix)
    except UnexpectedAnswerError as error:
        sys.exit(f"The simulator stopped. {error}")
    sys.stdout.write(
        f"{len(summary.finished)} of {VEHICLES} vehicles are ready for sale.\n"
        f"{summary.stopped} is stopped in {summary.place.status}, station"
        f" {summary.place.station}: {summary.reason} ({summary.defect}).\n"
    )


if __name__ == "__main__":
    main()

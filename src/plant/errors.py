"""Every error the API can answer with, and the only place that creates them.

After changing `ERRORS`, run `python -m plant.errors` to write docs/errors.md again.
"""

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import iter_route_contexts
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect

DOCUMENT = Path("docs/errors.md")
ADDRESS = "https://github.com/Felipecollantes/vehicle-plant/blob/main/docs/errors.md"
MEDIA_TYPE = "application/problem+json"

logger = logging.getLogger(__name__)


class Kind(NamedTuple):
    status: int
    title: str
    detail: str


# The code of a rule of the database is the name of its constraint.
ERRORS = {
    "invalid_request": Kind(
        422, "The request is not valid", "Correct the fields listed in `errors`"
    ),
    "malformed_request": Kind(
        400, "The request cannot be read", "Check its format and its headers"
    ),
    "not_found": Kind(404, "This address does not exist", "Check the address"),
    "vehicle_not_found": Kind(
        404, "The vehicle does not exist", "Load the list of vehicles again"
    ),
    "defect_not_found": Kind(
        404, "The defect does not exist", "Load the defects of the vehicle again"
    ),
    "method_not_allowed": Kind(
        405, "This address does not accept this method", "See the header `Allow`"
    ),
    "request_too_large": Kind(413, "The request is too large", "Send less data"),
    "vehicle_number_key": Kind(
        409, "The number already belongs to a vehicle", "Use another number"
    ),
    "vehicle_transition": Kind(
        409,
        "The vehicle cannot go from its status to that one",
        "Load the vehicle again and choose one of its next statuses",
    ),
    "vehicle_station": Kind(
        409,
        "The vehicle cannot go to that station",
        "Load the vehicle again: no station is skipped",
    ),
    "vehicle_open_defects": Kind(
        409, "The vehicle has open defects", "Resolve its open defects before moving it"
    ),
    "vehicle_pending_steps": Kind(
        409,
        "The station has steps without marking",
        "Mark every step of the station, also after returning from rework",
    ),
    "step_not_in_station": Kind(
        409,
        "The step is not one of the current station of the vehicle",
        "Load the steps of the vehicle again",
    ),
    "step_completion_once": Kind(
        409,
        "The step is already marked in this visit to the station",
        "Load the steps of the vehicle again",
    ),
    "defect_vehicle_closed": Kind(
        409,
        "The vehicle does not accept defects",
        "Put it on hold first. A scrapped one has no way back",
    ),
    "service_unavailable": Kind(
        503,
        "The service cannot answer now",
        "Wait and try again. Check first whether a change was saved",
    ),
    "internal_error": Kind(
        500, "Something failed on our side", "Report the `request_id`"
    ),
}
# What the framework rejects before reaching a route.
CODES = {
    400: "malformed_request",
    404: "not_found",
    405: "method_not_allowed",
    413: "request_too_large",
}
METHOD_NOT_ALLOWED = 405
RETRY_AFTER = {"Retry-After": "5"}


class FieldError(BaseModel):
    """One wrong field: `code` is stable, `detail` is only for developers."""

    location: str = Field(examples=["body"])
    field: str = Field(examples=["number"])
    code: str = Field(examples=["missing"])
    detail: str


class Problem(BaseModel):
    """The only shape of an error, from RFC 9457."""

    type: str
    code: str = Field(json_schema_extra={"enum": [*ERRORS]})
    title: str
    status: int
    detail: str
    request_id: str
    errors: list[FieldError] | None = None


class PlantError(Exception):
    """An error that a route decides: `code` is one of `ERRORS`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def answer(
    request: Request,
    code: str,
    errors: list[FieldError] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    kind = ERRORS[code]
    request.state.error = code
    problem = Problem(
        type=f"{ADDRESS}#{code}",
        code=code,
        title=kind.title,
        status=kind.status,
        detail=kind.detail,
        request_id=request.state.request_id,
        errors=errors,
    )
    return JSONResponse(
        problem.model_dump(exclude_none=True),
        kind.status,
        headers=headers,
        media_type=MEDIA_TYPE,
    )


def handle_plant_error(request: Request, error: PlantError) -> JSONResponse:
    return answer(request, error.code)


def handle_invalid_request(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    # Never the value that arrived: it could be personal or a secret.
    fields = [
        FieldError(
            location=str(each["loc"][0]),
            # Of a broken JSON it gives the position, which is not a field.
            field=""
            if each["type"] == "json_invalid"
            else ".".join(str(part) for part in each["loc"][1:]),
            code=each["type"],
            detail=each["msg"],
        )
        for each in error.errors()
    ]
    return answer(request, "invalid_request", fields)


def allowed_methods(request: Request) -> list[str]:
    """Return those of every route of the address: the framework gives one route's."""
    methods: set[str] = set()
    for route in iter_route_contexts(request.app.routes):
        if route.path_regex.match(request.scope["path"]):
            methods |= route.methods or set()
    return sorted(methods)


def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    if error.status_code not in CODES:
        raise error
    headers = error.headers
    if error.status_code == METHOD_NOT_ALLOWED:
        headers = {"Allow": ", ".join(allowed_methods(request))}
    response = answer(request, CODES[error.status_code], headers=headers)
    if isinstance(error.__cause__, ClientDisconnect):
        # The browser left before sending the whole body: nothing it sent was wrong.
        request.state.error = None
    return response


def handle_broken_rule(request: Request, error: psycopg.IntegrityError) -> JSONResponse:
    name = error.diag.constraint_name
    if name not in ERRORS:
        raise error
    return answer(request, name)


def handle_unavailable(
    request: Request, error: psycopg.OperationalError
) -> JSONResponse:
    logger.warning(
        "database unavailable",
        exc_info=error,
        extra={"fields": {"request_id": request.state.request_id}},
    )
    return answer(request, "service_unavailable", headers=RETRY_AFTER)


def install(app: FastAPI) -> None:
    """Anything else, or raised again here, is an `internal_error`: see logs.py."""
    app.exception_handler(PlantError)(handle_plant_error)
    app.exception_handler(RequestValidationError)(handle_invalid_request)
    app.exception_handler(HTTPException)(handle_http_error)
    app.exception_handler(psycopg.IntegrityError)(handle_broken_rule)
    # Also the lack of a free connection and a query that takes too long.
    app.exception_handler(psycopg.OperationalError)(handle_unavailable)


def describe() -> str:
    """Return docs/errors.md."""
    sections = "\n".join(
        f"## {code}\n\n{kind.status}. {kind.title}. {kind.detail}.\n"
        for code, kind in ERRORS.items()
    )
    return f"""# Errors of the API

Written by `python -m plant.errors` from `src/plant/errors.py`: do not edit it by hand.

Every error has the same shape, `{MEDIA_TYPE}` ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html)):

- `code`: stable. Use it to choose the message for the person; never read `title` or `detail` for that.
- `type`: the link to its section on this page.
- `title`, `status` and `detail`: what happened and what to do, for developers.
- `request_id`: finds the request in the logs. It is also in the header `X-Request-ID` of every answer.
- `errors`: only in `invalid_request`. The `location`, `field`, `code` and `detail` of each wrong field.

{sections}"""


if __name__ == "__main__":
    DOCUMENT.write_text(describe())

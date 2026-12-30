"""One line of JSON per event, and one event per request."""

import asyncio
import json
import logging
import time
import traceback
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import override
from uuid import uuid4

import psycopg
from fastapi import FastAPI, Request, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from plant import errors

SECONDS_PER_REQUEST = 15
TOO_LARGE = 413

logger = logging.getLogger(__name__)


def explain(error: BaseException) -> str:
    """Say what failed and where, without the data that some messages repeat."""
    # Of PostgreSQL only the first line: the next ones can hold the whole row. Nor
    # that one when the data was wrong, because it repeats it.
    known = isinstance(error, psycopg.Error) and not isinstance(
        error, psycopg.DataError
    )
    message = str(error).partition("\n")[0] if known else "message left out"
    where = "".join(traceback.format_tb(error.__traceback__))
    return f"{type(error).__name__}: {message}\n{where}"


class JsonFormatter(logging.Formatter):
    @override
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info and record.exc_info[1]:
            line["cause"] = explain(record.exc_info[1])
        return json.dumps(line)


def configure() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])


class AnswerAfterACut:
    """Answer in place of an app that stops without doing it because the browser left.

    A file of the web does that, and `follow_request` cannot wait for no answer.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        left = answered = False

        async def hear() -> Message:
            nonlocal left
            scope["state"]["asked"] = True
            message = await receive()
            left = left or message["type"] == "http.disconnect"
            return message

        async def say(message: Message) -> None:
            nonlocal answered
            await send(message)
            # Only now: the cut can cancel a send before anything leaves.
            answered = True

        # A real failure goes through: it is raised, not answered here.
        await self.app(scope, hear, say)
        if left and not answered:
            # Nobody receives it: any answer that is not an error would do.
            await Response(status_code=204)(scope, receive, send)


async def follow_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Number the request, limit its time and note how it ended."""
    start = time.perf_counter()
    request.state.request_id = uuid4().hex
    request.state.error = None
    request.state.given_up = False
    request.state.asked = False
    try:
        async with asyncio.timeout(SECONDS_PER_REQUEST):
            response = await call_next(request)
        if response.status_code == TOO_LARGE:
            # The framework replaces our answer with its own, which has another shape.
            response = errors.answer(request, "request_too_large")
    except TimeoutError:
        # The query goes on in its thread: this undoes the change, unless it was
        # already being saved. That is why the answer says to check it.
        request.state.given_up = True
        response = errors.answer(
            request, "service_unavailable", headers=errors.RETRY_AFTER
        )
    except Exception:
        # The cause stays in our records: the answer shows nothing internal.
        logger.exception(
            "unexpected error",
            extra={"fields": {"request_id": request.state.request_id}},
        )
        response = errors.answer(request, "internal_error")
    response.headers["X-Request-ID"] = request.state.request_id
    # A status that nobody is there to receive would not be true.
    # With `Expect`, asking would invite a body nobody read: then a cut stays unknown.
    unasked = "expect" in request.headers and not request.state.asked
    left = not unasked and await request.is_disconnected()
    # Without the query or the body: they could carry personal data.
    fields = {
        "request_id": request.state.request_id,
        "method": request.method,
        "path": request.url.path,
        "status": None if left else response.status_code,
        "error": request.state.error,
        "milliseconds": round((time.perf_counter() - start) * 1000, 1),
    }
    logger.info("request", extra={"fields": fields})
    return response


def install(app: FastAPI) -> None:
    """Add them around what is already added, which they must see from outside."""
    app.add_middleware(AnswerAfterACut)
    app.middleware("http")(follow_request)

"""One line of JSON per event, and one event per request."""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import override
from uuid import uuid4

from fastapi import Request, Response

from plant import errors

SECONDS_PER_REQUEST = 15
TOO_LARGE = 413

logger = logging.getLogger(__name__)


class JsonFormatter(logging.Formatter):
    @override
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            line["cause"] = self.formatException(record.exc_info)
        return json.dumps(line)


def configure() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])


async def follow_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Number the request, limit its time and note how it ended."""
    start = time.perf_counter()
    request.state.request_id = uuid4().hex
    request.state.error = None
    try:
        async with asyncio.timeout(SECONDS_PER_REQUEST):
            response = await call_next(request)
        if response.status_code == TOO_LARGE:
            # The framework replaces our answer with its own, which has another shape.
            response = errors.answer(request, "request_too_large")
    except TimeoutError:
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
    # Without the query or the body: they could carry personal data.
    fields = {
        "request_id": request.state.request_id,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "error": request.state.error,
        "milliseconds": round((time.perf_counter() - start) * 1000, 1),
    }
    logger.info("request", extra={"fields": fields})
    return response

"""The API of the plant. README.md says how to start it."""

import asyncio
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.openapi.utils import get_openapi

from plant import defects, errors, journey, line, logs, vehicles
from plant.database import CONNECTIONS, create_pool

MAX_BODY_BYTES = 64 * 1024
WEB = Path("web/dist")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    logs.configure()
    app.state.turns = asyncio.Semaphore(CONNECTIONS)
    # It does not wait for the database: without it, each request answers 503.
    with create_pool(os.environ["DATABASE_URL"]) as app.state.pool:
        yield


def describe_contract() -> dict[str, Any]:
    """Return the OpenAPI contract, with the real media type of the errors."""
    if app.openapi_schema is None:
        contract = get_openapi(title=app.title, version=app.version, routes=app.routes)
        for path in contract["paths"].values():
            for operation in path.values():
                content = operation["responses"]["default"]["content"]
                content[errors.MEDIA_TYPE] = content.pop("application/json")
        app.openapi_schema = contract
    return app.openapi_schema


app = FastAPI(
    title="Vehicle plant",
    lifespan=lifespan,
    # Whoever generates a client gets `move_vehicle`, not the whole address.
    generate_unique_id_function=lambda route: route.name,
    responses={"default": {"model": errors.Problem, "description": "An error"}},
)
app.openapi = describe_contract
# Before `follow_request`, which hides from it the size of the answer.
app.add_middleware(GZipMiddleware)
app.middleware("http")(logs.follow_request)
errors.install(app)

# Here and not in `app`: there it would answer after `follow_request`, without our shape.
api = APIRouter(prefix="/api", max_body_size=MAX_BODY_BYTES)
api.include_router(vehicles.router)
api.include_router(journey.router)
api.include_router(defects.router)
api.include_router(line.router)
app.include_router(api)

# The API also works alone, without having built the web.
if WEB.is_dir():
    app.frontend("/", directory=WEB)

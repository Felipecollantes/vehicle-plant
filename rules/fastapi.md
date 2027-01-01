# Python 3.14 + FastAPI 0.168 + psycopg 3.3 (src/)

Commands: `ruff format`, `ruff check`, `ty check`, `pytest`, all inside check.
Sources (2026-12-29): fastapi.tiangolo.com/async, /tutorial/handling-errors, /tutorial/dependencies/dependencies-with-yield,
/advanced/request-body-limits; psycopg.org/psycopg3/docs/basic/params.html, /api/pool.html; rfc-editor.org/rfc/rfc9457.html.

## Before using what the project does not use yet
Your memory may be of an older version. Read first how the installed one does it. If it disagrees with this sheet or
with the code of the project, they win. A guide does not decide to add a package.
- FastAPI: `.venv/lib/python3.14/site-packages/fastapi/.agents/skills/fastapi/SKILL.md`, its official guide. It says
  which file of `references/` has the rest: open only the one of your task.
- psycopg: psycopg.org/psycopg3/docs.

## Check already rejects
SQL built at run time (psycopg asks for `LiteralString`, so `ty` rejects it) and `typing.cast`,
which would hide it; missing types; `fetchone()` used without checking None; `except Exception`;
mutable default arguments; dates without time zone; `print`; blocking calls the linter knows
inside `async`; more than 5 arguments; complexity over 8; more than 30 statements; `Depends`
without `Annotated`; SQLAlchemy outside migrations; `type: ignore` without a code; a `noqa` that
is not needed; a rule of the database without its error; docs/errors.md out of date.

## Rules
- Write endpoints with `def`, not `async def`: psycopg waits, and inside `async` it
  stops every other request. No tool catches this.
- The database owns the rules. The API translates the constraint name into the error
  `code`; it does not check the rule a second time.
- Only `errors.py` creates error answers. A route raises `PlantError("code")` or lets the
  database fail. Bad: `HTTPException(404, "no vehicle")` Good: `PlantError("vehicle_not_found")`
- Declare the return type of every endpoint. It is the contract and it hides columns.
- One request, one transaction: ask for `Database`. Never call another service inside it.
- Note every change in `audit_log`, in the same transaction.
- What arrives forbids unknown fields and limits its length.
- Never call `.encode()` on SQL: bytes are the one way past `ty`.
- Name the columns you select; never `select *`. Every list has a limit.
- Every outgoing call has a timeout and an answer for when it expires.
- Never log a body, a query string, secrets, tokens or personal data.
- Test through the API with a real PostgreSQL and the permissions of `app`, not a fake one.

## Mistakes we already made
- 2026-12-27: a pool created at import time died after the first test → open it in `lifespan`.
- 2026-12-27: the transaction closed after answering → `Depends(..., scope="function")`.
- 2026-12-29: with `max_body_size` in `FastAPI()`, the framework replaced our answer with plain
  text → put it in the router.

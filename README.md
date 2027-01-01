A vehicle assembly plant: vehicles move from station to station, and none advances with an open defect. For now it is a
PostgreSQL database, an API that creates vehicles, marks their steps, moves them, keeps their defects and summarises the
line, a simulator that takes vehicles through the whole plant, and a web in Spanish and English that lists the vehicles.

Not built yet: in the web, the data of the screen of the monitor of the line (the screen is there, empty), marking steps,
moving vehicles (releasing is one of those moves), and opening and resolving defects; the agent that will investigate
problems; and the rules that `docs/domain.md` marks as pending.

`docs/domain.md` says which rules are already enforced and which are pending; `docs/errors.md`, every error that the API
can answer with. [docs/architecture.md](docs/architecture.md) shows the main parts that exist, and why.

Run every command from the root of the repository.

## Install

Needs [uv](https://docs.astral.sh/uv/) and [Node](https://nodejs.org/) 24 with npm 11.10 or later. The last line downloads the browsers of the tests,
once.

```sh
uv sync
npm --prefix web ci
npm --prefix web exec -- playwright install chromium webkit
```

## Start the database

Needs Docker. It starts PostgreSQL on port 5432 of this computer and waits until it answers.

```sh
docker compose up -d --wait
```

Create or update the tables. This address is the local administrator of `compose.yaml`:

```sh
MIGRATION_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres uv run --locked alembic upgrade head
```

The migrations create the user `app` without a password. Give it one: the command asks for it twice and does not show it.

```sh
docker compose exec db psql -U postgres -c '\password app'
```

## Start the API

Needs the database running and a file outside the repository, here `~/plant.env`, with the address of the database and
the password you gave to `app`:

```
DATABASE_URL=postgresql://app:<password>@localhost:5432/postgres
```

Inside an address, some signs of the password are written differently: `@` is `%40`, `/` is `%2F` and `%` is `%25`.

```sh
uv run --locked --env-file ~/plant.env uvicorn plant.api:app --no-access-log
```

Try it at http://localhost:8000/docs. Each request leaves a line of JSON with its `request_id`; `--no-access-log` avoids
a second line that would include the query string.

After changing the list of errors, write its document again:

```sh
uv run --locked python -m plant.errors
```

`web/openapi.json` is the contract of the API, for whoever uses it. After changing a route, a model or the
list of errors, write it again; with `--check` it only says whether it is out of date:

```sh
uv run --locked python -m plant.contract
```

## Open the web

The API serves it at http://localhost:8000, if it was already built when the API started:

```sh
npm --prefix web run client
npm --prefix web run build
```

While you change it, this shows each change at once at http://localhost:5173. It needs the API running:

```sh
npm --prefix web run dev
```

## Launch the simulator

Needs the API running. It takes twenty vehicles through the whole plant as a person would, only through the API. Some have
a defect and are repaired; one keeps it open and stays stopped. It ends saying which one and why, or stops at the first
answer it does not expect. It leaves its vehicles in the database, and no route deletes them.

```sh
uv run --locked python -m plant.simulator http://localhost:8000 7
```

The `7` is the seed: the same one repeats the same decisions, and another one takes other paths. To launch it again with the
same database, change the start of the vehicle numbers with `--prefix`, here `SECOND`.

```sh
uv run --locked python -m plant.simulator http://localhost:8000 7 --prefix SECOND
```

## Check

Needs everything of "Install", Git, a local `main` branch to compare with and the database running. It must say `ACCEPTED`.
The tests create their own databases and delete them. They use the local administrator; for another
server, set `TEST_DATABASE_URL`.

```sh
uv run --locked scripts/check.py
```

What it checks is in `scripts/checks.toml`, in three parts: `--part python`, `chromium` or `webkit` runs only one.
If the same files already passed in this computer, it says so and runs nothing: `--again` repeats it, for example to
look for a test that fails only sometimes. GitHub always runs everything.

## Remove the rules one by one

Run it after changing a rule or its tests. It removes the rules of the migrations one by one, each from a copy of the
project, runs the tests of the database and lists the rules that no test misses. Needs the database running and between
7 and 15 minutes, depending on how busy the computer is.

```sh
uv run --locked scripts/remove_rules.py
```

It only knows the kinds of rule listed in `RULES`, at the top of the script. If it finds another, it stops and shows it.

## Measure with a high load

Needs Docker, 5 GB of disk and a few minutes. It starts another database, on port 5433 and limited to 2 GB of memory,
fills it with a million invented vehicles and times the queries. The results are in `docs/performance.md`.

```sh
docker compose -f performance/compose.yaml up -d --wait
MIGRATION_DATABASE_URL=postgresql://postgres:postgres@localhost:5433/postgres uv run --locked alembic upgrade head
uv run --locked python performance/load.py
uv run --locked python performance/measure.py
```

From a container, `localhost` is the container itself: write `host.docker.internal` in `MIGRATION_DATABASE_URL`, and set
`PERFORMANCE_DATABASE_URL` to the same address for the scripts. The API of the last step needs it in `DATABASE_URL` too.

To see how it was without the indexes, remove them, measure, and create them again:

```sh
MIGRATION_DATABASE_URL=postgresql://postgres:postgres@localhost:5433/postgres uv run --locked alembic downgrade 0003
uv run --locked python performance/measure.py
MIGRATION_DATABASE_URL=postgresql://postgres:postgres@localhost:5433/postgres uv run --locked alembic upgrade head
```

To time the API too, start it with the address of that database and the permissions of `app`, and in another terminal ask
it from several people at once. Do it last: it leaves thousands of new vehicles, and to measure the rest again you have to
delete the database and load it.

```sh
DATABASE_URL="postgresql://postgres:postgres@localhost:5433/postgres?options=-c%20role%3Dapp" \
  uv run --locked uvicorn plant.api:app --no-access-log --port 8001
uv run --locked python performance/api.py
```

Delete that database, and only that one:

```sh
docker compose -f performance/compose.yaml down -v
```

## Judge a branch like GitHub

Commit first. It uses the check of `main`, and not the one of the branch. It also runs nothing if the same files
already passed with that same check:

```sh
scripts/as-github
```

If it prints a `NOTICE`, the pull request changes a rule, a test or a package. That is not an error, but the owner accepts
it when they approve: `rules.yml` says it in the pull request, and a new commit takes the approval away.

## Launch the builder

Runs in the box, with the database running, `claude` and the `gh` session of the agent, and a file with the task
(here, `task.md`). It edits the current folder and pushes; nobody answers it, so it does not open the pull request.
It stops at about 2 USD; change it with `BUDGET_USD`.

```sh
AGENT=claude ROLE=build scripts/agent prompts/build.md task.md
```

## Launch the reviewer

Needs `claude` and `gh`, both with a session started, and the number of a pull request (here, 12).
It only reads. It stops at about 0.50 USD; change it with `BUDGET_USD`.

```sh
AGENT=claude scripts/review 12
```

With `AGENT=codex`, the reviewer needs the `codex` command instead of `claude`, and there is no spending limit.

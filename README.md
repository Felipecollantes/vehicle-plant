A small Python model of a vehicle assembly plant: vehicles move from station to station, and none advances with an open defect.

Run every command from the root of the repository.

## Install

Needs [uv](https://docs.astral.sh/uv/).

```sh
uv sync
```

## Check

Needs uv, Git and a local `main` branch to compare with. It must say `ACCEPTED`.

```sh
uv run --locked scripts/check.py
```

## Launch the builder

Needs the `claude` command with a session started, and a file with the task (here, `task.md`).
It edits the current folder. It stops at about 2 USD; change it with `BUDGET_USD`.

```sh
AGENT=claude ROLE=build scripts/agent prompts/build.md task.md
```

## Launch the reviewer

Needs `claude` and `gh`, both with a session started, and the number of a pull request (here, 12).
It only reads. It stops at about 0.50 USD; change it with `BUDGET_USD`.

```sh
AGENT=claude scripts/review 12
```

With `AGENT=codex`, both need the `codex` command instead of `claude`, and there is no spending limit.

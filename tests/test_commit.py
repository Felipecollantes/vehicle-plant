"""Run the real .githooks/pre-commit with a fake `uv` and a fake second look."""

import os
import subprocess
from pathlib import Path

import pytest
from test_review import add_program

# Each fake notes its name and arguments in the same list, so the order is seen too.
FAKE = """#!/bin/sh
echo "${0##*/} $*" >> "${0%/*}/calls"
"""
CHECK = "uv run --locked scripts/check.py"
SECOND_LOOK = {"COMMIT_REVIEW": "second-look run --fast"}


def run_hook(
    folder: Path, settings: dict[str, str], check: int = 0, second_look: int = 0
) -> tuple[int, list[str]]:
    """Return the exit code of the hook and what it ran, in order."""
    add_program(folder, "uv", f"{FAKE}exit {check}\n")
    add_program(folder, "second-look", f"{FAKE}exit {second_look}\n")
    # Only these variables: your COMMIT_REVIEW must not run, nor what your PATH adds.
    environment = {"PATH": f"{folder}{os.pathsep}{os.defpath}", **settings}
    result = subprocess.run(["./.githooks/pre-commit"], check=False, env=environment)
    return result.returncode, (folder / "calls").read_text().splitlines()


def test_failed_check_stops_the_commit_before_the_second_look(tmp_path: Path) -> None:
    assert run_hook(tmp_path, SECOND_LOOK, check=7) == (7, [CHECK])


def test_second_look_runs_after_a_good_check(tmp_path: Path) -> None:
    assert run_hook(tmp_path, SECOND_LOOK) == (0, [CHECK, "second-look run --fast"])


def test_second_look_that_rejects_stops_the_commit(tmp_path: Path) -> None:
    code, _ = run_hook(tmp_path, SECOND_LOOK, second_look=3)
    assert code == 3


@pytest.mark.parametrize("settings", [{}, {"COMMIT_REVIEW": ""}])
def test_good_check_is_enough_without_a_second_look(
    tmp_path: Path, settings: dict[str, str]
) -> None:
    assert run_hook(tmp_path, settings) == (0, [CHECK])

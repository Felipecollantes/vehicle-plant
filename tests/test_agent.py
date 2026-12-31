"""Run the real scripts/agent as builder with a fake `gh` and a fake `claude`."""

import os
import subprocess
from pathlib import Path

from test_review import add_program

# Any other call to `gh` fails.
FAKE_GH = """#!/bin/sh
case "$*" in
  "api user --jq .login") cat "$(dirname "$0")/account" ;;
  *) echo "Unexpected call: gh $*" >&2; exit 1 ;;
esac
"""
# One argument in each line: the list of permissions is a single one, with spaces inside.
FAKE_CLAUDE = """#!/bin/sh
printf '%s\\n' "$@" > "$(dirname "$0")/arguments"
cat > /dev/null
"""


def run_builder(folder: Path, account: str) -> subprocess.CompletedProcess[str]:
    add_program(folder, "gh", FAKE_GH)
    add_program(folder, "claude", FAKE_CLAUDE)
    (folder / "account").write_text(f"{account}\n")
    # Only these variables: a BUDGET_USD or MODEL of yours must not change the result.
    environment = {
        "PATH": f"{folder}{os.pathsep}{os.defpath}",
        "AGENT": "claude",
        "ROLE": "build",
    }
    return subprocess.run(
        ["./scripts/agent", "prompts/build.md"],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )


def test_builder_may_push_but_not_open_a_pull_request(tmp_path: Path) -> None:
    result = run_builder(tmp_path, "felipecollantes-agent")
    assert result.returncode == 0, result.stderr
    arguments = (tmp_path / "arguments").read_text().splitlines()
    # Another mode could allow everything, whatever the list says.
    assert arguments[arguments.index("--permission-mode") + 1] == "acceptEdits"
    allowed = arguments[arguments.index("--allowedTools") + 1].split(",")
    assert "Bash(git push *)" in allowed
    # Also the wider ones, which would include opening it.
    wide = ("Bash(gh", "Bash(*")
    assert [each for each in allowed if each == "Bash" or each.startswith(wide)] == []


def test_builder_stops_before_claude_with_another_account(tmp_path: Path) -> None:
    result = run_builder(tmp_path, "somebody-else")
    assert result.returncode == 2
    # An unknown combination ends with 2 as well.
    assert "with the account felipecollantes-agent" in result.stderr
    assert not (tmp_path / "arguments").exists()

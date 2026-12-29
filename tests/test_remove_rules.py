"""Prove scripts/remove_rules.py with a small project that needs no database."""

import re
import runpy
from collections.abc import Callable
from pathlib import Path

import pytest

SCRIPT = runpy.run_path("scripts/remove_rules.py")
MIGRATION = """
create table door (color text not null, side text not null unique);
def downgrade
drop table door -- not null
"""
START = """
from pathlib import Path
RULES = Path("migrations/versions/0001.py").read_text()
def test_rules():
"""


type Run = Callable[..., tuple[object, str]]


@pytest.fixture
def run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Run:
    """Run the script in a new project and return its exit code and what it says."""

    def run_in_project(test: str, migration: str = MIGRATION) -> tuple[object, str]:
        monkeypatch.chdir(tmp_path)
        files = {
            Path("migrations/versions/0001.py"): migration,
            Path("tests/test_database.py"): test,
        }
        for file, text in files.items():
            file.parent.mkdir(parents=True)
            file.write_text(text)
        with pytest.raises(SystemExit) as end:
            SCRIPT["main"]()
        assert {file: file.read_text() for file in files} == files
        return end.value.code, capsys.readouterr().out

    return run_in_project


def test_a_rule_that_no_test_misses_is_reported(run: Run) -> None:
    code, output = run(START + '    assert " unique" in RULES')
    assert code == 1
    assert output.count("UNNOTICED: not null") == 2
    assert "noticed by test_rules: unique" in output
    assert "3 rules removed, 2 without a test" in output


def test_all_the_rules_are_proven(run: Run) -> None:
    code, output = run(START + f"    assert RULES == {MIGRATION!r}")
    assert code == 0
    assert "3 rules removed, 0 without a test" in output


def test_a_failure_by_chance_proves_nothing(run: Run, tmp_path: Path) -> None:
    test = f"""
    once = Path({str(tmp_path / "failed_once")!r})
    if " unique" not in RULES and not once.exists():
        once.touch()
        raise ConnectionError
"""
    code, output = run(START + test, MIGRATION.replace("text not null", "text"))
    assert code == 1
    assert "BROKEN, test_rules fails only sometimes: unique" in output


def test_nothing_is_removed_if_the_tests_already_fail(run: Run) -> None:
    code, output = run(START + "    assert False")
    assert "must pass before removing anything" in str(code)
    assert "removed" not in output


def test_each_copy_lacks_one_rule_and_keeps_the_way_back() -> None:
    copies = [each.text for each in SCRIPT["removals"]("0001.py", MIGRATION)]
    assert copies == [
        MIGRATION.replace("color text not null", "color text"),
        MIGRATION.replace("side text not null", "side text"),
        MIGRATION.replace(" unique", ""),
    ]


@pytest.mark.parametrize("rule", SCRIPT["RULES"])
def test_every_kind_of_rule_is_found_in_the_migrations(rule: str) -> None:
    migrations = [
        file.read_text().split("def downgrade")[0]
        for file in Path(SCRIPT["MIGRATIONS"]).glob("*.py")
    ]
    assert any(re.search(rule, text) for text in migrations)


def test_the_write_that_makes_others_wait_becomes_a_read() -> None:
    file = "migrations/versions/0002_guards.py"
    read = (
        "select status into current_status from public.vehicle"
        " where id = new.vehicle_id;"
    )
    copies = SCRIPT["removals"](file, Path(file).read_text())
    assert sum(read in each.text for each in copies) == 1

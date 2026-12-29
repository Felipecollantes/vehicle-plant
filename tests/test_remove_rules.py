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


ONE_RULE = """
create table door (side text unique);
def downgrade
"""
# A test that needs something prepared before it starts, like those of the database.
PREPARED = """
from pathlib import Path
import pytest
RULES = Path("migrations/versions/0001.py").read_text()
BEFORE = Path({before!r})
@pytest.fixture
def database():
    {prepare}
def test_rules(database):
    {check}
"""


@pytest.mark.parametrize(
    ("prepare", "check", "answer"),
    [
        (
            "pass",
            'assert " unique" in RULES or BEFORE.exists() or BEFORE.touch()',
            "BROKEN, test_rules does not fail again",
        ),
        (
            "assert not BEFORE.exists()",
            'assert " unique" in RULES or BEFORE.touch()',
            "BROKEN, test_rules does not fail again",
        ),
        (
            'assert " unique" in RULES',
            "pass",
            "BROKEN, the tests could not run",
        ),
        (
            'assert " unique" in RULES, "InvalidForeignKey"',
            "pass",
            "noticed by the migrations, which do not apply",
        ),
    ],
)
def test_only_a_test_that_fails_twice_proves_a_rule(
    run: Run, tmp_path: Path, prepare: str, check: str, answer: str
) -> None:
    before = str(tmp_path / "before")
    test = PREPARED.format(before=before, prepare=prepare, check=check)
    code, output = run(test, ONE_RULE)
    assert f"{answer}: unique" in output
    assert code == (not answer.startswith("noticed"))


def test_going_back_without_the_rule_does_not_count_as_a_proof(run: Run) -> None:
    migration = """
create index door_side on door (side);
def downgrade
drop index door_side;
"""
    test = '    assert "create index" in RULES or "drop index if exists door_side" in RULES'
    code, output = run(START + test, migration)
    assert code == 1
    assert "UNNOTICED: create index" in output


@pytest.mark.parametrize(
    "rule",
    [
        "side text check (length(trim(lower(side))) > 0)",
        "open boolean default true",
        "exclude using gist (side with =)",
        "create or replace trigger door_guard before update on door",
        "alter table door enable row level security",
    ],
)
def test_an_unknown_kind_of_rule_stops_the_script(run: Run, rule: str) -> None:
    code, output = run(START + "    pass", f"{rule}\ndef downgrade\n")
    assert str(code).startswith("Add this kind of rule to RULES:")
    assert rule in str(code)
    assert output == ""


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

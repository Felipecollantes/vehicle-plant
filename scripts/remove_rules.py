"""Remove the rules of the database one by one and say which ones no test misses.

It works on copies of the project. It needs the database running, like the tests.
"""

import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

AT_ONCE = 4
MIGRATIONS = "migrations/versions"

# What a rule looks like in a migration, and what is left when it is removed.
RULES = {
    r" not null": "",
    r" unique": "",
    r" default (?:now\(\)|'\w+'|\d+)": "",
    r" references \w+ \(id\)": "",
    r" check \((?:[^()]|\([^()]*\))*\)": "",
    r"raise exception [^;]*;": "null;",
    # One of the conditions about the station, and one of the allowed transitions.
    r"\((?:new|old)\.status [^()]*\)": "(false)",
    r"(?<!in )\('\w+', '\w+'\)": "('none', 'none')",
    r"create trigger [^;]*;": "",
    r"create index [^;]*;": "",
    r"grant [^;%]*;": "",
    r"execute format\('revoke [^;]*;": "null;",
    r"\bpublic\.": "",
    r"update public\.vehicle set status = status (where [^;]*?)\s+"
    r"returning status into current_status;": (
        r"select status into current_status from public.vehicle \1;"
    ),
}


class Removal(NamedTuple):
    file: str
    rule: str
    text: str


def removals(file: str, text: str) -> Iterator[Removal]:
    """Give the file as it would be without each of its rules."""
    end = text.index("def downgrade")
    for pattern, rest in RULES.items():
        for found in re.finditer(pattern, text[:end]):
            line = text.count("\n", 0, found.start()) + 1
            rule = " ".join(found[0].split())[:70]
            place = f"{file}:{line} {text.splitlines()[line - 1].strip()}"
            without = text[: found.start()] + found.expand(rest) + text[found.end() :]
            yield Removal(file, f"{rule}\n  {place}", without)


def run_tests(removal: Removal | None) -> str:
    """Return what the tests say of a copy of the project without that rule."""
    with TemporaryDirectory() as folder:
        copy = Path(folder) / "copy"
        ignored = shutil.ignore_patterns(".*", "__pycache__")
        shutil.copytree(".", copy, ignore=ignored)
        if removal:
            # Going back must not fail just because the rule is no longer there.
            text = re.sub(
                r"\bdrop (trigger|index) ", r"drop \1 if exists ", removal.text
            )
            (copy / removal.file).write_text(text)
        command = [sys.executable, "-BPm", "pytest", "-qx", "tests/test_database.py"]
        result = subprocess.run(
            command, cwd=copy, check=False, capture_output=True, text=True
        )
    if result.returncode == 0:
        return "UNNOTICED"
    failed = re.search(r"^FAILED \S+::(\w+)", result.stdout, re.MULTILINE)
    return f"noticed by {failed[1]}" if failed else "BROKEN: the tests could not run"


def main() -> None:
    if (answer := run_tests(None)) != "UNNOTICED":
        sys.exit(f"The tests must pass before removing anything: {answer}")
    files = sorted(Path(MIGRATIONS).glob("*.py"))
    every = [each for file in files for each in removals(str(file), file.read_text())]
    unproven = 0
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for removal, answer in zip(every, pool.map(run_tests, every), strict=True):
            unproven += not answer.startswith("noticed")
            print(f"{answer}: {removal.rule}", flush=True)
    print(f"\n{len(every)} rules removed, {unproven} without a test that proves them")
    sys.exit(unproven > 0)


if __name__ == "__main__":
    main()

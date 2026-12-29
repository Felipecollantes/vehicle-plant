"""The single gate: your computer and GitHub run it, whoever wrote the change.

Run it from the folder you want to check.
"""

import ast
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from difflib import unified_diff
from fnmatch import fnmatch
from hashlib import sha256
from pathlib import Path

BASE_REF = os.environ.get("BASE_REF", "main")

# Every command in the list must succeed.
COMMANDS = {
    "style": ["ruff format --check .", "ruff check ."],
    "types": ["ty check"],
    # -B: do not keep a compiled copy that could outlive a quick change.
    "tests": ["python -BPm pytest -q"],
}
# Files that judge the work, state its rules, instruct an agent or run by themselves.
PROTECTED = """
    scripts/check.py *AGENTS.md *CLAUDE.md rules/* prompts/* docs/domain.md
    .githooks/* *.claude/* *.codex/* *.mcp.json *.vscode/* orca.yaml
    *pyproject.toml *conftest.py *pytest.* *tox.ini *setup.cfg *ruff.toml *ty.toml *uv.toml
"""
# In a project file, a new version needs no permission; a new name does.
EXACT_VERSION = re.compile(r'(?<===)[\w.]+(?=")')
TEST_FILE = re.compile(r"(.*/)?test_\w+\.py")
# Comments and calls that switch off a rule or a test.
SWITCHED_OFF = re.compile(
    r"#\s*(?:noqa|ruff:|(?:type|ty):\s*ignore).*"
    r"|\bpytest\.(?:mark\.)?(?:skip|xfail).*"
)
# Basic patterns; they do not replace a dedicated tool.
SECRETS = re.compile(
    rb"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[\w-]{20,}"
    rb"|\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_\w{22,}"
    # A password inside an address, unless it is a placeholder or the address is local.
    rb"|://[^\s:/@]*:(?![${<])[^\s/@\"'`]{8,}@"
    rb"(?!(?:localhost|127\.0\.0\.1|\[::1\]|db|host\.docker\.internal)(?![\w.,-]))"
)

type Texts = dict[str, str]


def run(*command: str) -> tuple[bool, str]:
    result = subprocess.run(
        command, check=False, capture_output=True, encoding="utf-8", errors="replace"
    )
    return result.returncode == 0, result.stdout + result.stderr


def first_failure(commands: list[str]) -> str:
    """Return the end of the first failing command's output, or nothing."""
    for command in commands:
        ok, output = run(*command.split())
        if not ok:
            return f"$ {command}\n" + "\n".join(output.strip().splitlines()[-25:])
    return ""


def find_secrets(files: list[str]) -> str:
    found = [name for name in files if SECRETS.search(Path(name).read_bytes())]
    return f"Possible key in: {', '.join(found)}" if found else ""


def read_changes(files: list[str]) -> tuple[Texts, Texts]:
    """Return each changed file as it was in the base branch and as it is now."""
    has_base, listing = run("git", "ls-tree", "-rz", "--name-only", BASE_REF)
    if not has_base:
        if "BASE_REF" in os.environ:
            sys.exit(f"Base not found: {BASE_REF}")
        return {}, {}
    base = set(listing.split("\0"))
    _, touched = run("git", "diff", "-z", "--no-renames", "--name-only", BASE_REF)
    names = sorted((set(touched.split("\0")) | (set(files) - base)) - {""})
    before = {
        name: run("git", "show", f"{BASE_REF}:{name}")[1] if name in base else ""
        for name in names
    }
    now = {
        name: Path(name).read_text("utf-8", "replace") if Path(name).is_file() else ""
        for name in names
    }
    return before, now


def expectations_in(node: ast.AST) -> list[str]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return ["a test"] if node.name.startswith("test_") else []
    if isinstance(node, ast.Assert):
        return [ast.unparse(node)]
    if not isinstance(node, ast.Call):
        return []
    called = ast.unparse(node.func)
    if called.endswith("parametrize"):
        cases = getattr(node.args[-1], "elts", node.args[-1:])
        return [f"case {ast.unparse(case)}" for case in cases]
    return [ast.unparse(node)] if re.search(r"\b(raises|assert_\w+)$", called) else []


def find_expectations(name: str, text: str) -> list[str]:
    """List what a test file checks, whatever its layout."""
    if not TEST_FILE.fullmatch(name):
        return []
    try:
        nodes = ast.walk(ast.parse(text))
    except SyntaxError:
        return []
    return [each for node in nodes for each in expectations_in(node)]


def find_switched_off(name: str, text: str) -> list[str]:
    return SWITCHED_OFF.findall(text) if name.endswith(".py") else []


def lost(
    old: Texts, new: Texts, find: Callable[[str, str], list[str]], sign: str
) -> Texts:
    """Return what `find` sees in `old` and not in `new`. Moving it is not losing it."""
    missing = Counter(each for name in old for each in find(name, old[name]))
    missing.subtract(each for name in new for each in find(name, new[name]))
    report = {}
    for name in old:
        gone = Counter(find(name, old[name])) - Counter(find(name, new[name]))
        report[name] = "".join(f"{sign}{each}\n" for each in sorted(gone & missing))
    return report


def show_change(before: str, now: str) -> str:
    if not before or "\0" in now:
        return "+new file, or not text\n"
    lines = list(unified_diff(before.splitlines(), now.splitlines(), n=0, lineterm=""))
    return "".join(f"{line}\n" for line in lines[2:] if not line.startswith("@@"))


def changed_rules(name: str, before: str, now: str) -> str:
    if not any(fnmatch(name, pattern) for pattern in PROTECTED.split()):
        return ""
    if name.endswith("pyproject.toml"):
        before, now = (EXACT_VERSION.sub("", text) for text in (before, now))
    return show_change(before, now) if before != now or not before else ""


def ask_permission(before: Texts, now: Texts) -> str:
    """Show what only the person can accept, and the code that accepts exactly that."""
    checks = lost(before, now, find_expectations, "-")
    exceptions = lost(now, before, find_switched_off, "+")
    report, exact = "", ""
    for name in before:
        rules = changed_rules(name, before[name], now[name])
        if detail := rules + checks[name] + exceptions[name]:
            report += f"{name}\n{detail}"
            exact += f"{name}\0{before[name]}\0{now[name]}\0"
    code = f"ok-{sha256(exact.encode()).hexdigest()[:12]}"
    if not report or os.environ.get("ALLOWED") == code:
        return ""
    return f"{report}If the person accepts all this: ALLOWED: {code}"


def main() -> None:
    ok, listing = run(
        "git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"
    )
    if not ok:
        sys.exit("Git does not answer: did you run git init?")
    files = [name for name in listing.split("\0") if Path(name).is_file()]

    failures = {
        "secrets": find_secrets(files),
        "permission": ask_permission(*read_changes(files)),
    }
    failures |= {name: first_failure(commands) for name, commands in COMMANDS.items()}
    for name, detail in failures.items():
        print(f"FAIL {name}\n{detail}" if detail else f"PASS {name}")

    rejected = [name for name, detail in failures.items() if detail]
    if rejected:
        sys.exit(f"\nREJECTED: {', '.join(rejected)}")
    print("\nACCEPTED")


if __name__ == "__main__":
    main()

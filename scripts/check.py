"""The single gate: your computer and GitHub run it, whoever wrote the change.

Run it from the folder you want to check. With --rules it runs nothing of that folder:
it only writes what the person accepts when they approve.
"""

import ast
import gzip
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from collections.abc import Callable
from difflib import unified_diff
from fnmatch import fnmatch
from pathlib import Path

BASE_REF = os.environ.get("BASE_REF", "main")

# Every command in the list must succeed.
COMMANDS = {
    "style": ["ruff format --check .", "ruff check ."],
    "types": ["ty check"],
    # Like python -BP, but the workers inherit it: nothing of the folder replaces a module,
    # and no compiled copy outlives a quick change.
    "tests": [
        "env PYTHONSAFEPATH=1 PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -n 4"
    ],
}
COMMANDS["style"] += ["npm --prefix web run style"]
COMMANDS["types"] += [
    "python -m plant.contract --check",
    "npm --prefix web run client",
    "npm --prefix web run types",
]
# The web first: the API is tested while it serves it.
COMMANDS["tests"].insert(0, "npm --prefix web run build")
COMMANDS["tests"].append("npm --prefix web run tests")
MAX_JAVASCRIPT = 150_000  # compressed bytes that the first screen loads
# Files that judge the work, state its rules, instruct an agent or run by themselves.
PROTECTED = """
    scripts/* *AGENTS.md *CLAUDE.md rules/* prompts/* docs/domain.md
    .github/* .githooks/* *.gitignore *.gitmodules *.ignore *.claude/* *.codex/* *.mcp.json *.vscode/* orca.yaml
    *pyproject.toml *conftest.py *pytest.* *tox.ini *setup.cfg *ruff.toml *ty.toml *uv.toml
    *package.json *.npmrc *playwright.config.* *biome.json* *tsconfig*.json *-snapshots/*
    web/tests/plant.ts web/tests/server.py
"""
# In a project file, a new version is not a new rule; a new name is.
EXACT_VERSION = re.compile(r'(?<===)[\w.]+(?=")|(?<=": ")\d+\.\d+\.\d[\w.+-]*(?=")')
TEST_FILE = re.compile(r"(.*/)?test_\w+\.py")
# Comments and calls that switch off a rule or a test.
SWITCHED_OFF = re.compile(
    r"#\s*(?:noqa|ruff:|(?:type|ty):\s*ignore).*"
    r"|\bpytest\.(?:mark\.)?(?:skip|xfail).*"
    r"|(?:biome-ignore|@ts-[ein]).*"
    r"|\b(?:test|describe)\.(?:skip|only|fixme|fail|slow|setTimeout|configure)\b.*"
)
# Basic patterns; they do not replace a dedicated tool.
SECRETS = re.compile(
    rb"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[\w-]{20,}"
    rb"|\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_\w{22,}"
    # A password inside an address, unless it is a placeholder or the address is local.
    rb"|://[^\s:/@]*:(?![${<])[^\s/@\"'`]{8,}@"
    rb"(?!(?:localhost|127\.0\.0\.1|\[::1\]|db|host\.docker\.internal)(?![\w.,-]))"
)

# What Git keeps of a file besides its text.
KINDS = {"100644": "file", "100755": "program", "120000": "link"}
# They count as printable and nobody sees them.
EMPTY = "\u115f\u1160\u2800\u3164\uffa0"
MAX_NOTICE = 60_000  # characters: GitHub accepts a few more in a comment

type Texts = dict[str, str]
type Kinds = dict[str, tuple[str, str]]


def run(*command: str) -> tuple[bool, str]:
    result = subprocess.run(command, check=False, capture_output=True)
    # Every byte, also in a file name: Python would change some ends of line.
    return result.returncode == 0, os.fsdecode(result.stdout + result.stderr)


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


def read_exactly(raw: bytes) -> str:
    """Keep every byte: two different files never give the same text."""
    try:
        text = raw.decode()
    except UnicodeDecodeError:
        text = "\0"
    # Only what is not text has this mark.
    return "\0" + raw.decode("latin-1") if "\0" in text else text


def read_base(name: str) -> str:
    command = ["git", "show", f"{BASE_REF}:{name}"]
    return read_exactly(subprocess.run(command, check=True, capture_output=True).stdout)


def read_now(name: str) -> str:
    path = Path(name)
    if path.is_symlink():
        return read_exactly(os.fsencode(path.readlink()))
    return read_exactly(path.read_bytes()) if path.is_file() else ""


def read_kind(name: str) -> str:
    path = Path(name)
    if path.is_symlink():
        return "link"
    if not path.is_file():
        return "nothing"
    return "program" if path.stat().st_mode & 0o100 else "file"


def read_changes(files: list[str]) -> tuple[Texts, Texts, Kinds]:
    """Return each changed file in the base branch and now: its text and what it is."""
    has_base, listing = run("git", "ls-tree", "-rz", BASE_REF)
    if not has_base:
        if "BASE_REF" in os.environ:
            sys.exit(f"Base not found: {BASE_REF}")
        return {}, {}, {}
    entries = [entry.partition("\t") for entry in listing.split("\0") if entry]
    # Another repository inside this one has no kind: .gitmodules brings it.
    base = {
        name: KINDS[facts.split()[0]]
        for facts, _, name in entries
        if facts.split()[0] in KINDS
    }
    _, touched = run("git", "diff", "-z", "--no-renames", "--name-only", BASE_REF)
    names = sorted((set(touched.split("\0")) | (set(files) - set(base))) - {""})
    before = {name: read_base(name) if name in base else "" for name in names}
    kinds = {name: (base.get(name, "nothing"), read_kind(name)) for name in names}
    return before, {name: read_now(name) for name in names}, kinds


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
    except SyntaxError:  # every line counts, so that nothing goes away unseen
        return [line for line in text.split("\n") if line.strip()]
    return [each for node in nodes for each in expectations_in(node)]


def find_switched_off(name: str, text: str) -> list[str]:
    return SWITCHED_OFF.findall(text) if name.endswith((".py", ".ts", ".tsx")) else []


def find_browser_tests(name: str, text: str) -> list[str]:
    """Return each line outside the tests of a Playwright file, and each whole test."""
    if not name.endswith(".spec.ts"):
        return []
    helpers, *tests = re.split(r"(?m)^(?=[ \t]*test\b)", text)
    # A new import is not less proof; a screen size that goes away is.
    found = re.findall(r"(?m)^(?!import\b).+", helpers) + tests
    return [re.sub(r"\s|,(?=\s*[)}\]])|[\s});]+$", "", each) for each in found]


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
    # Not splitlines: it drops characters that end a line for Python and nobody sees.
    lines = list(unified_diff(before.split("\n"), now.split("\n"), n=0, lineterm=""))
    return "".join(f"{line}\n" for line in lines[2:] if not line.startswith("@@"))


def changed_rules(name: str, before: str, now: str, kinds: tuple[str, str]) -> str:
    is_rule = any(fnmatch(name, pattern) for pattern in PROTECTED.split())
    # A link can put any text in the place of a rule.
    if not is_rule and kinds[1] != "link":
        return ""
    if name.endswith(("pyproject.toml", "package.json")):
        before, now = (EXACT_VERSION.sub("", text) for text in (before, now))
    kind = f"({kinds[0]} -> {kinds[1]})\n" if kinds[0] != kinds[1] else ""
    # Its bytes say if it is an image: a name can hide a text or a link.
    is_image = all(text[:5] in ("", "\0\x89PNG") for text in (before, now))
    if before != now and name.endswith(".png") and is_image:
        return f"{kind}(another image)\n"
    return kind + (show_change(before, now) if before != now else "")


def find_rules(before: Texts, now: Texts, kinds: Kinds) -> str:
    """Return what the person accepts when they approve: rules, and less proof."""
    checks = lost(before, now, find_expectations, "-")
    exceptions = lost(now, before, find_switched_off, "+")
    browser = lost(before, now, find_browser_tests, "-")
    report = ""
    for name in before:
        rules = changed_rules(name, before[name], now[name], kinds[name])
        if browser[name] and not rules:
            rules = show_change(before[name], now[name])
        if detail := rules + checks[name] + exceptions[name]:
            safe_name = name.replace("\n", "\\n")
            report += f"=== {safe_name}\n{detail}"
    return show(report)


def show(text: str) -> str:
    """Write what nobody would see: invisible characters, and spaces that push text away."""
    text = "".join(
        each if is_visible(each) or each == "\n" else ascii(each)[1:-1] for each in text
    )
    return re.sub(" {30,}", lambda spaces: f" [{len(spaces[0])} spaces] ", text)


def is_visible(character: str) -> bool:
    is_mark = unicodedata.category(character).startswith("M")
    return character.isprintable() and not is_mark and character not in EMPTY


def write_notice(rules: str) -> str:
    """Tell the person, in the pull request, what their approval accepts."""
    if not rules:
        return (
            "No change found in the rules, in the list of packages or in what the tests check.\n"
            "Not seen here: new versions, and other ways of making a test worth less."
        )
    rest = ""
    if len(rules) > MAX_NOTICE:
        rest = "\n**It does not fit: read it whole in the log of the original.**\n"
        names = re.findall(r"(?m)^=== .+\n", rules)
        rules = f"{len(names)} files:\n{''.join(names)}\n{rules}"[:MAX_NOTICE]
    return (
        "**Your approval accepts these changes in the rules, the tests or the packages.**\n"
        # No line of the rules starts with this mark, so they cannot close the block.
        f"\n```diff\n{rules}\n```\n{rest}"
    )


def check_web() -> str:
    """Return packages from an unofficial address, and a first screen that is too heavy."""
    problems = ""
    try:
        lock = json.loads(Path("web/package-lock.json").read_text("utf-8"))
        packages = lock["packages"].items()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return f"web/package-lock.json cannot be read: {error!r}"
    for place, package in packages:
        name = place.rpartition("node_modules/")[2]
        file = f"{name.rpartition('/')[2]}-{package.get('version')}.tgz"
        official = f"https://registry.npmjs.org/{name}/-/{file}"
        # One that travels inside another has no address of its own.
        is_inside = package.get("inBundle") and place.count("node_modules/") > 1
        if name and package.get("resolved", is_inside and official) != official:
            problems += f"Not the official address: {place}\n"
    page = Path("web/dist/index.html")
    scripts = re.findall(r'"/?([^"]+\.js)"', page.read_text()) if page.is_file() else []
    files = [(page.parent / each).read_bytes() for each in scripts]
    size = sum(len(gzip.compress(file)) for file in files)
    if size > MAX_JAVASCRIPT:
        problems += f"First screen: {size} bytes of JavaScript, over {MAX_JAVASCRIPT}\n"
    return problems


def main() -> None:
    ok, listing = run(
        "git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"
    )
    if not ok:
        sys.exit("Git does not answer: did you run git init?")
    files = [name for name in listing.split("\0") if Path(name).is_file()]

    rules = find_rules(*read_changes(files))
    if sys.argv[1:] == ["--rules"]:
        print(write_notice(rules))
        print(rules, file=sys.stderr)  # the log has it whole, whatever its length
        return
    if rules:
        print(f"NOTICE for the person who approves\n{rules}")

    failures = {"secrets": find_secrets(files)}
    failures |= {name: first_failure(commands) for name, commands in COMMANDS.items()}
    failures["web"] = check_web()
    for name, detail in failures.items():
        # A file name may not be text.
        detail = detail.encode("utf-8", "backslashreplace").decode()
        print(f"FAIL {name}\n{detail}" if detail else f"PASS {name}")

    rejected = [name for name, detail in failures.items() if detail]
    if rejected:
        sys.exit(f"\nREJECTED: {', '.join(rejected)}")
    print("\nACCEPTED")


if __name__ == "__main__":
    main()

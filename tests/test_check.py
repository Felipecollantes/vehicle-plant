"""What the gate must notice, beyond the tools it calls."""

import json
import os
import runpy
from pathlib import Path

import pytest

CHECK = runpy.run_path("scripts/check.py")
# In two pieces, so that the gate does not find an address with a password here.
PASSWORD = ":" + "correct-horse"


@pytest.mark.parametrize(
    ("address", "is_secret"),
    [
        (f"postgresql://app{PASSWORD}@plant.example.com/plant", True),
        (f"redis://{PASSWORD}@cache.example.com:6379", True),
        (f"postgresql://app{PASSWORD}@localhost.example.com/plant", True),
        (f"postgresql://app{PASSWORD}@localhost,plant.example.com/plant", True),
        (f"postgresql://app{PASSWORD}$9@plant.example.com/plant", True),
        (f"postgresql://app{PASSWORD}:9@plant.example.com/plant", True),
        (f"postgresql://app{PASSWORD[:9]}@plant.example.com/plant", True),
        (f"postgresql://app{PASSWORD[:8]}@plant.example.com/plant", False),
        (f"postgresql://app{PASSWORD}@localhost:5432/plant", False),
        (f"postgresql://app{PASSWORD}@[::1]:5432/plant", False),
        (f"postgresql://app{PASSWORD}@127.0.0.1/plant", False),
        (f"postgresql://app{PASSWORD}@db:5432/plant", False),
        (f"postgresql://app{PASSWORD}@host.docker.internal:5432/plant", False),
        ("postgresql://app:${APP_PASSWORD}@plant.example.com/plant", False),
        ("postgresql://app:<your-password>@plant.example.com/plant", False),
        ("https://example.com:8000/users/@someone", False),
        ("http://example.com:8000','mail':'someone@example.com", False),
    ],
)
def test_a_password_in_an_address_is_a_secret_unless_it_is_local(
    tmp_path: Path, address: str, is_secret: bool
) -> None:
    file = tmp_path / "settings.txt"
    file.write_text(f'DATABASE_URL="{address}"\n')
    assert bool(CHECK["find_secrets"]([str(file)])) == is_secret


def test_changing_the_business_rules_asks_for_permission() -> None:
    before = {"docs/domain.md": "No vehicle advances with an open defect.\n"}
    now = {"docs/domain.md": "Any vehicle advances.\n"}
    assert "ALLOWED: ok-" in CHECK["ask_permission"](before, now)


@pytest.mark.parametrize(
    ("before", "now"),
    [
        ("expect(status).toBe(404);", "expect(status).toBe(200);"),
        ('page.click("a");', 'page.click("a", { force: true });'),
        ('test("it opens"', 'test.skip("it opens"'),
        ("[320, 1280]", "[1280]"),
    ],
)
def test_changing_a_browser_test_asks_for_permission(before: str, now: str) -> None:
    text = (
        'import { expect, test } from "@playwright/test";\n\n'
        "const WIDTHS = [320, 1280];\n\n"
        'test("it opens", async ({ page }) => {\n'
        '  page.click("a");\n  expect(status).toBe(404);\n});\n'
    )
    assert before in text
    name = "web/tests/home.spec.ts"
    ask = CHECK["ask_permission"]
    assert "ALLOWED: ok-" in ask({name: text}, {name: text.replace(before, now)})
    assert not ask({name: text}, {name: text + 'test("another", () => {});\n'})


def test_a_package_asks_for_permission_and_a_version_does_not() -> None:
    name, text = "web/package.json", '{"dependencies": {"react": "19.3.1"}}\n'
    ask = CHECK["ask_permission"]
    assert not ask({name: text}, {name: text.replace("19.3.1", "19.3.2")})
    another = text.replace('"react"', '"left-pad": "1.3.0", "react"')
    assert "ALLOWED: ok-" in ask({name: text}, {name: another})


@pytest.mark.parametrize("comment", ["// biome-ignore lint: x", "// @ts-ignore"])
def test_switching_off_a_rule_of_the_web_asks_for_permission(comment: str) -> None:
    name = "web/src/main.tsx"
    before, now = {name: "render();\n"}, {name: f"{comment}\nrender();\n"}
    assert "ALLOWED: ok-" in CHECK["ask_permission"](before, now)


def write_web(folder: Path, address: str, script: bytes) -> None:
    packages = {"": {}, "node_modules/react": {"version": "1.0.0", "resolved": address}}
    (folder / "web/dist").mkdir(parents=True)
    (folder / "web/package-lock.json").write_text(json.dumps({"packages": packages}))
    (folder / "web/dist/index.html").write_text('<script src="/main.js"></script>')
    (folder / "web/dist/main.js").write_bytes(script)


@pytest.mark.parametrize(
    ("server", "size", "problem"),
    [
        ("https://registry.npmjs.org", 1_000, ""),
        ("https://registry.example.com", 1_000, "Not the official address"),
        ("https://registry.npmjs.org", 151_000, "First screen"),
    ],
)
def test_the_web_uses_official_packages_and_opens_with_little_javascript(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: str,
    size: int,
    problem: str,
) -> None:
    # Random bytes, because they cannot be compressed.
    write_web(tmp_path, f"{server}/react/-/react-1.0.0.tgz", os.urandom(size))
    monkeypatch.chdir(tmp_path)
    found = CHECK["check_web"]()
    assert found.startswith(problem)
    assert bool(found) == bool(problem)


def test_a_broken_list_of_packages_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_web(tmp_path, "", b"")
    monkeypatch.chdir(tmp_path)
    lock = Path("web/package-lock.json")
    for text in ("<<<<<<< HEAD\n", "{}"):
        lock.write_text(text)
        assert "cannot be read" in CHECK["check_web"]()
    lock.unlink()
    assert "cannot be read" in CHECK["check_web"]()


def test_hiding_files_from_the_tools_asks_for_permission() -> None:
    before, now = {".gitignore": "dist/\n"}, {".gitignore": "dist/\nweb/src/\n"}
    assert "ALLOWED: ok-" in CHECK["ask_permission"](before, now)


@pytest.mark.parametrize(
    ("package", "is_official"),
    [
        ({"version": "1.0.0", "inBundle": True}, True),
        ({"version": "1.0.0"}, False),
        (
            {"version": "1.0.0", "inBundle": True, "resolved": "https://a.example"},
            False,
        ),
    ],
)
def test_only_a_package_inside_another_has_no_address(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    package: dict[str, object],
    is_official: bool,
) -> None:
    write_web(tmp_path, "", b"")
    monkeypatch.chdir(tmp_path)
    for place, accepted in (
        ("node_modules/a/node_modules/react", is_official),
        ("node_modules/react", False),
    ):
        lock = json.dumps({"packages": {place: package}})
        Path("web/package-lock.json").write_text(lock)
        assert (CHECK["check_web"]() == "") == accepted

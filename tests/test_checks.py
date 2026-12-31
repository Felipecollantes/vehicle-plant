"""What this project asks from the common check. How it works is proven in the factory."""

import re
import tomllib
from pathlib import Path

CHECKS = tomllib.loads(Path("scripts/checks.toml").read_text())


def test_every_browser_is_checked() -> None:
    """A new project of Playwright that nobody runs would look good."""
    config = Path("web/playwright.config.ts").read_text()
    browsers = re.findall(r'\{ name: "([\w-]+)"', config)
    commands = " ".join(
        each for check in CHECKS["checks"] for each in check["commands"]
    )
    assert browsers
    assert sorted(browsers) == sorted(re.findall(r"--project=([\w-]+)", commands))


def test_what_the_browser_tests_run_on_is_told_to_the_person() -> None:
    helpers = {"web/tests/plant.ts", "web/tests/server.py"}
    assert helpers <= set(CHECKS["protected"])
    assert all(Path(name).is_file() for name in helpers)

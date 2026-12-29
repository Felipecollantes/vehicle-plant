"""Keep the OpenAPI contract in a file, for whoever uses the API.

After changing a route, a model or the list of errors, run `python -m plant.contract`
to write web/openapi.json again.
"""

import argparse
import json
import sys
from pathlib import Path

from plant.api import app

DOCUMENT = Path("web/openapi.json")


def describe() -> str:
    """Return web/openapi.json."""
    return json.dumps(app.openapi(), indent=2) + "\n"


def is_current() -> bool:
    return DOCUMENT.is_file() and DOCUMENT.read_text() == describe()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m plant.contract")
    parser.add_argument("--check", action="store_true", help="only say if it is old")
    if not parser.parse_args().check:
        DOCUMENT.parent.mkdir(exist_ok=True)
        DOCUMENT.write_text(describe())
    elif not is_current():
        sys.exit(f"{DOCUMENT} is missing or old. Run: python -m plant.contract")


if __name__ == "__main__":
    main()

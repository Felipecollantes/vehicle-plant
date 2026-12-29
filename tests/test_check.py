"""What the gate must notice, beyond the tools it calls."""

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

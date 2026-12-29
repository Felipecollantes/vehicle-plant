"""Prove that the saved contract is the one of the API."""

import sys
from pathlib import Path

import pytest

from plant import contract


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def launch(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> None:
    monkeypatch.setattr(sys, "argv", ["contract", *arguments])
    contract.main()


def test_the_contract_in_the_repository_is_up_to_date() -> None:
    assert contract.DOCUMENT.read_text() == contract.describe()


def test_it_accepts_the_contract_it_writes(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launch(monkeypatch)
    assert (folder / contract.DOCUMENT).read_text().endswith("\n}\n")
    launch(monkeypatch, "--check")


@pytest.mark.parametrize("old", ["{}\n", None])
def test_an_old_or_missing_contract_says_how_to_write_it(
    folder: Path, monkeypatch: pytest.MonkeyPatch, old: str | None
) -> None:
    document = folder / contract.DOCUMENT
    if old is not None:
        document.parent.mkdir()
        document.write_text(old)
    with pytest.raises(SystemExit, match="Run: .*python -m plant.contract"):
        launch(monkeypatch, "--check")
    # Checking does not write.
    assert document.is_file() == (old is not None)

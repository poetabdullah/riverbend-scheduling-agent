"""Where the API finds the clinic's seed: an explicit setting, a clone, or the wheel (R-56)."""

from __future__ import annotations

from pathlib import Path

import pytest

from riverbend.api import env
from riverbend.api.env import DEFAULT_SEED_PATH, seed_path_from_env


@pytest.fixture
def nowhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working directory with no seed, and no packaged copy either."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(env, "PACKAGED_SEED_PATH", tmp_path / "not" / "there.json")
    return tmp_path


def test_an_explicit_setting_wins_over_everything(nowhere: Path) -> None:
    (nowhere / "data").mkdir()
    (nowhere / "data" / "seed.json").write_text("{}")
    assert seed_path_from_env({"RIVERBEND_SEED_PATH": "/etc/clinic.json"}) == Path(
        "/etc/clinic.json"
    )


def test_a_clone_uses_the_seed_in_its_data_folder(nowhere: Path) -> None:
    (nowhere / "data").mkdir()
    (nowhere / "data" / "seed.json").write_text("{}")
    assert seed_path_from_env({}) == DEFAULT_SEED_PATH


def test_an_installed_package_uses_the_copy_it_carries(
    nowhere: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    packaged = nowhere / "site-packages" / "riverbend" / "data" / "seed.json"
    packaged.parent.mkdir(parents=True)
    packaged.write_text("{}")
    monkeypatch.setattr(env, "PACKAGED_SEED_PATH", packaged)
    assert seed_path_from_env({}) == packaged


def test_a_stray_seed_in_the_working_directory_does_not_replace_the_packaged_copy(
    nowhere: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An installed service started in a folder that holds another clinic's data/seed.json must
    still serve its own facts."""
    packaged = nowhere / "packaged.json"
    packaged.write_text("{}")
    monkeypatch.setattr(env, "PACKAGED_SEED_PATH", packaged)
    (nowhere / "data").mkdir()
    (nowhere / "data" / "seed.json").write_text('{"another": "clinic"}')
    assert seed_path_from_env({}) == packaged
    assert seed_path_from_env({"RIVERBEND_SEED_PATH": "/etc/clinic.json"}) == Path(
        "/etc/clinic.json"
    )


def test_with_no_seed_anywhere_the_error_will_name_the_default(nowhere: Path) -> None:
    assert seed_path_from_env({}) == DEFAULT_SEED_PATH

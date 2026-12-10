"""The model downloader checks every archive against a pinned SHA-256 and unpacks safely (R-168)."""

from __future__ import annotations

import hashlib
import io
import tarfile
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path
from typing import BinaryIO

import fetch_voice_models as fetch
import pytest


def archive(name: str, files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as tar:
        for path, data in files.items():
            info = tarfile.TarInfo(f"{name}/{path}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def opener_for(payload: bytes, seen: list[str] | None = None) -> fetch.Opener:
    def open_url(url: str) -> AbstractContextManager[BinaryIO]:
        if seen is not None:
            seen.append(url)
        return nullcontext(io.BytesIO(payload))

    return open_url


def asset_for(payload: bytes, *, name: str = "model", is_archive: bool = True) -> fetch.Asset:
    return fetch.Asset(
        name, "https://example.invalid/model", hashlib.sha256(payload).hexdigest(), is_archive
    )


def test_an_archive_is_checked_unpacked_and_placed(tmp_path: Path) -> None:
    payload = archive("model", {"a.onnx": b"weights"})
    assert fetch.install(asset_for(payload), tmp_path, opener_for(payload)) is True
    assert (tmp_path / "model" / "a.onnx").read_bytes() == b"weights"
    assert [path.name for path in tmp_path.iterdir()] == ["model"]  # no scratch left behind


def test_a_single_file_is_checked_and_placed(tmp_path: Path) -> None:
    payload = b"onnx bytes"
    asset = asset_for(payload, name="vad.onnx", is_archive=False)
    assert fetch.install(asset, tmp_path, opener_for(payload)) is True
    assert (tmp_path / "vad.onnx").read_bytes() == payload


def test_a_changed_download_is_refused_and_nothing_is_kept(tmp_path: Path) -> None:
    payload = archive("model", {"a.onnx": b"weights"})
    asset = asset_for(payload)
    with pytest.raises(fetch.ChecksumMismatch, match="expected"):
        fetch.install(asset, tmp_path, opener_for(payload + b"tampered"))
    assert list(tmp_path.iterdir()) == []


def test_what_is_already_there_is_not_downloaded_again(tmp_path: Path) -> None:
    (tmp_path / "model").mkdir()
    seen: list[str] = []
    assert fetch.install(asset_for(b"x"), tmp_path, opener_for(b"x", seen)) is False
    assert seen == []


def test_an_archive_that_escapes_its_folder_is_refused(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as tar:
        info = tarfile.TarInfo("../escape.txt")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    payload = buffer.getvalue()
    with pytest.raises(tarfile.TarError):
        fetch.install(asset_for(payload), tmp_path / "models", opener_for(payload))
    assert not (tmp_path / "escape.txt").exists()


def test_main_reports_each_asset_and_the_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = archive("model", {"a.onnx": b"w"})
    code = fetch.main(
        ["--dir", str(tmp_path)], assets=[asset_for(payload)], opener=opener_for(payload)
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "model: checking, downloading if missing" in out  # said before the wait, not after
    assert out.index("checking") < out.index("model: downloaded")
    assert (
        fetch.main(
            ["--dir", str(tmp_path)], assets=[asset_for(payload)], opener=opener_for(payload)
        )
        == 0
    )
    assert "already present" in capsys.readouterr().out


def test_main_fails_with_a_message_when_a_check_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = archive("model", {"a.onnx": b"w"})
    code = fetch.main(
        ["--dir", str(tmp_path)], assets=[asset_for(payload)], opener=opener_for(b"other")
    )
    assert code == 1
    assert "failed" in capsys.readouterr().out


def test_the_pinned_assets_are_well_formed() -> None:
    assert len({asset.name for asset in fetch.ASSETS}) == len(fetch.ASSETS) == 3
    for asset in fetch.ASSETS:
        assert len(asset.sha256) == 64
        int(asset.sha256, 16)
        assert asset.url.startswith("https://github.com/k2-fsa/sherpa-onnx/releases/download/")

"""Download the speech models into the models folder, checking each against a pinned SHA-256.

`make voice-models` runs this once (about 830 MB). `voice_models.json` pins the archives as the
sherpa-onnx project published them on 9 December 2026; a changed archive fails the check instead
of being trusted (R-168). Archives are unpacked with the `data` filter, which refuses paths that
escape the target folder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from urllib.request import urlopen

from riverbend.voice.config import default_models_dir

CHUNK = 1 << 20


@dataclass(frozen=True)
class Asset:
    name: str  # the file or folder that must exist afterwards
    url: str
    sha256: str
    archive: bool


PINS = Path(__file__).with_name("voice_models.json")
ASSETS = tuple(Asset(**entry) for entry in json.loads(PINS.read_text(encoding="utf-8")))

Opener = Callable[[str], AbstractContextManager[BinaryIO]]


class ChecksumMismatch(RuntimeError):
    pass


def _download(url: str, destination: Path, opener: Opener) -> str:
    digest = hashlib.sha256()
    with opener(url) as response, destination.open("wb") as out:
        while chunk := response.read(CHUNK):
            digest.update(chunk)
            out.write(chunk)
    return digest.hexdigest()


def install(asset: Asset, models_dir: Path, opener: Opener = urlopen) -> bool:
    """Fetch one asset unless it is already there. Returns True when it downloaded."""
    target = models_dir / asset.name
    if target.exists():
        return False
    models_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=models_dir) as scratch:
        download = Path(scratch) / "download"
        found = _download(asset.url, download, opener)
        if found != asset.sha256:
            raise ChecksumMismatch(f"{asset.name}: expected {asset.sha256}, got {found}")
        if asset.archive:
            unpacked = Path(scratch) / "unpacked"
            with tarfile.open(download, "r:bz2") as archive:
                archive.extractall(unpacked, filter="data")
            shutil.move(unpacked / asset.name, target)
        else:
            shutil.move(download, target)
    return True


def main(
    argv: Sequence[str] | None = None,
    *,
    assets: Sequence[Asset] = ASSETS,
    opener: Opener = urlopen,
) -> int:
    parser = argparse.ArgumentParser(description="Download the voice models.")
    parser.add_argument("--dir", type=Path, help="Models folder (default: RIVERBEND_VOICE_MODELS).")
    args = parser.parse_args(argv)
    configured = os.environ.get("RIVERBEND_VOICE_MODELS", "").strip()
    models_dir = args.dir or (Path(configured) if configured else default_models_dir())
    for asset in assets:
        print(f"{asset.name}: checking, downloading if missing (can take a while)...", flush=True)
        try:
            fetched = install(asset, models_dir, opener)
        except (OSError, ChecksumMismatch, tarfile.TarError) as problem:
            print(f"{asset.name}: failed: {problem}")
            return 1
        print(f"{asset.name}: {'downloaded' if fetched else 'already present'}")
    print(f"Models are in {models_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

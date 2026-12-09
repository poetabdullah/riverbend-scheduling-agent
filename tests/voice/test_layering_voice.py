"""Layering for the voice package (R-166): the CLI and the voice layer never import each other,
the worker knows nothing of the agent or the API, and only one file touches sherpa-onnx."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "riverbend"


def imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def offenders(folder: Path, forbidden: tuple[str, ...], *, skip: tuple[str, ...] = ()) -> list[str]:
    return [
        f"{path.relative_to(SRC)}: {name}"
        for path in sorted(folder.rglob("*.py"))
        if path.name not in skip
        for name in imports(path)
        if name.startswith(forbidden)
    ]


def test_the_voice_package_does_not_import_the_text_cli() -> None:
    assert offenders(SRC / "voice", ("riverbend.cli",)) == []


def test_the_text_cli_does_not_import_the_voice_package() -> None:
    assert [n for n in imports(SRC / "cli.py") if n.startswith("riverbend.voice")] == []


def test_the_worker_knows_nothing_of_the_agent_the_api_or_the_storage() -> None:
    forbidden = (
        "riverbend.agent",
        "riverbend.api",
        "riverbend.storage",
        "riverbend.cli",
        "anthropic",
    )
    assert offenders(SRC / "voice" / "worker", forbidden) == []


def test_only_the_engines_file_imports_the_speech_library() -> None:
    assert offenders(SRC / "voice", ("sherpa_onnx",), skip=("engines.py",)) == []


def test_the_server_side_never_imports_the_worker_or_the_speech_library() -> None:
    server_side = [
        SRC / "voice" / name for name in ("server.py", "session.py", "supervisor.py", "main.py")
    ]
    names = {name for path in server_side for name in imports(path)}
    assert not {n for n in names if n.startswith(("sherpa_onnx", "riverbend.voice.worker"))}


def test_the_worker_imports_no_network_library_so_no_audio_can_leave_the_machine() -> None:
    network = (
        "socket", "ssl", "http", "urllib", "httpx", "httpx2", "requests", "aiohttp",
        "websockets", "anthropic", "ftplib", "smtplib",
    )  # fmt: skip
    assert offenders(SRC / "voice" / "worker", network) == []

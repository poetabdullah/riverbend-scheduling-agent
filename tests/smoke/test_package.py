"""Smoke layer: prove the built package works, not just the source tree.

uv build -> install the wheel into a fresh venv -> import it -> run the CLI -> start the API and
hit one route. Needs network to install dependencies, so this layer runs via `make build-smoke`.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, check=True, cwd=cwd, timeout=300)


@pytest.fixture(scope="module")
def built_wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    uv = shutil.which("uv")
    assert uv is not None, "uv must be on PATH"
    work = tmp_path_factory.mktemp("smoke-wheel")
    run(uv, "build", "--wheel", "--out-dir", str(work), str(ROOT))
    return next(work.glob("riverbend_scheduling_agent-*.whl"))


@pytest.fixture(scope="module")
def venv_python(built_wheel: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    uv = shutil.which("uv")
    assert uv is not None, "uv must be on PATH"
    work = tmp_path_factory.mktemp("smoke")
    wheel = built_wheel
    run(uv, "venv", str(work / "venv"), "--python", sys.executable)
    python = work / "venv" / "bin" / "python"
    # Constrain dependencies to uv.lock so an upstream release cannot turn CI red by itself.
    constraints = work / "constraints.txt"
    run(
        uv,
        "export",
        "--locked",
        "--no-dev",
        "--no-emit-project",
        "--no-hashes",
        "--format",
        "requirements-txt",
        "-o",
        str(constraints),
        cwd=ROOT,
    )
    run(uv, "pip", "install", "--python", str(python), "-c", str(constraints), str(wheel))
    return python


def test_the_wheel_carries_the_clinics_seed_unchanged(built_wheel: Path) -> None:
    with zipfile.ZipFile(built_wheel) as wheel:
        carried = wheel.read("riverbend/data/seed.json")
    assert carried == (ROOT / "data" / "seed.json").read_bytes()  # a copy, byte for byte


def test_an_installed_package_finds_its_seed_outside_a_clone(
    venv_python: Path, tmp_path: Path
) -> None:
    out = run(
        str(venv_python),
        "-I",
        "-c",
        "from riverbend.api.env import seed_path_from_env as f; print(f({}))",
        cwd=tmp_path,  # no data/ folder here
    )
    found = Path(out.stdout.strip())
    assert "site-packages" in found.parts
    assert found.is_file()


def test_package_imports_from_the_wheel_not_the_source_tree(
    venv_python: Path, tmp_path: Path
) -> None:
    out = run(
        str(venv_python), "-I", "-c", "import riverbend; print(riverbend.__file__)", cwd=tmp_path
    )
    assert "site-packages" in out.stdout


def test_cli_entrypoint_runs(venv_python: Path, tmp_path: Path) -> None:
    help_out = run(str(venv_python.parent / "riverbend"), "--help", cwd=tmp_path)
    assert "--api-url" in help_out.stdout
    module_out = run(str(venv_python), "-I", "-m", "riverbend", "--help", cwd=tmp_path)
    assert "--model" in module_out.stdout


@pytest.fixture
def api_url(venv_python: Path, tmp_path: Path) -> Iterator[str]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    log = (tmp_path / "server.log").open("w")  # what the server prints, shown if it never answers
    server = subprocess.Popen(
        [
            str(venv_python),
            "-I",
            "-m",
            "uvicorn",
            "riverbend.api.app:create_app",
            "--factory",
            "--port",
            str(port),
        ],
        cwd=tmp_path,
        # No RIVERBEND_SEED_PATH: the installed package must find its own seed.
        env={**os.environ, "RIVERBEND_DB_PATH": str(tmp_path / "smoke.db")},
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.terminate()
        server.wait(timeout=10)
        log.close()


def test_api_starts_and_serves_a_route(api_url: str, tmp_path: Path) -> None:
    deadline = time.monotonic() + 30
    while True:
        try:
            with urllib.request.urlopen(f"{api_url}/health", timeout=2) as response:
                assert response.status == 200
                assert b'"ok"' in response.read()
            break
        except urllib.error.URLError, ConnectionError:
            if time.monotonic() > deadline:
                log = (tmp_path / "server.log").read_text()
                pytest.fail(f"API did not answer {api_url}/health in 30s; server log:\n{log}")
            time.sleep(0.25)
    with urllib.request.urlopen(f"{api_url}/appointment-types", timeout=5) as response:
        assert len(json.loads(response.read())) == 4  # the migrated database and seed are wired
    wrong = urllib.request.Request(  # the real default delay path, in the installed package
        f"{api_url}/appointment-lookup",
        data=json.dumps({"code": "NOPE2345"}).encode(),
        headers={"Content-Type": "application/json", "X-Session-Id": "smoke-lookup-0001"},
    )
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(wrong, timeout=10)
    with refused.value:  # an HTTPError is also the open response: close it
        assert refused.value.code == 404
        assert json.loads(refused.value.read())["code"] == "not_found"
    seed = json.loads((ROOT / "data" / "seed.json").read_text(encoding="utf-8"))
    with urllib.request.urlopen(f"{api_url}/clinic-info", timeout=5) as response:
        assert json.loads(response.read())["name"] == seed["hospital"]["name"]

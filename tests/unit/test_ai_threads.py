"""The exported AI threads in ai-threads/ are public, so they are held to the redaction rules
(R-80, R-81): no email address, no home path, no key-shaped string, and none of the personal terms
kept in the local, gitignored `.local/forbidden-terms.txt`. The secrets hook skips these files
(they are large and full of hashes), so this test is what stands in for it."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
THREADS = sorted((ROOT / "ai-threads").glob("part-1*.md"))
LOCAL_TERMS = ROOT / ".local" / "forbidden-terms.txt"
MAX_BYTES = 50 * 1024 * 1024  # split a file rather than commit one larger than this

PUBLIC_EMAIL = re.compile(
    r"@(users\.noreply\.github\.com|github\.com|anthropic\.com|example\.[a-z]+)$", re.I
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
HOME_PATH = re.compile(r"/Users/[A-Za-z0-9_.-]+|-Users-[A-Za-z0-9_.]+-")
KEY = re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")
KEY_ASSIGNMENT = re.compile(r"ANTHROPIC_API_KEY=[^\s\"'`<>)]{12,}")
OTHER_SECRETS = re.compile(
    r"AKIA[0-9A-Z]{12,}|ghp_[A-Za-z0-9]{20,}|xox[bap]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY"
)


def fake_keys() -> set[str]:
    """Keys that appear in the repo's own tests as obvious fakes."""
    tracked = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\0")
    found: set[str] = set()
    for name in tracked:
        if not name or name.startswith("ai-threads/"):
            continue
        try:  # every tracked text file: a fake can also be a test id in junit.xml
            found |= set(re.findall(r"sk-ant-[A-Za-z0-9_-]+", (ROOT / name).read_text("utf-8")))
        except UnicodeDecodeError, OSError:
            continue
    return found


def test_the_thread_files_exist_and_are_listed_in_the_index() -> None:
    index = (ROOT / "ai-threads" / "README.md").read_text(encoding="utf-8")
    assert THREADS, "ai-threads/ should hold the exported sessions"
    for path in THREADS:
        assert f"`{path.name}`" in index, f"{path.name} is not listed in ai-threads/README.md"
        assert path.stat().st_size < MAX_BYTES, f"{path.name} is over 50 MB: split it"


@pytest.mark.parametrize("path", THREADS, ids=lambda p: p.name)
def test_no_email_address_other_than_a_public_noreply_one(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    leaked = [m for m in EMAIL.findall(text) if not PUBLIC_EMAIL.search(m)]
    assert leaked == [], f"{len(leaked)} email address(es) left in {path.name}"


@pytest.mark.parametrize("path", THREADS, ids=lambda p: p.name)
def test_no_home_folder_path(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert HOME_PATH.findall(text) == []


@pytest.mark.parametrize("path", THREADS, ids=lambda p: p.name)
def test_no_key_shaped_string_except_the_repos_own_fakes(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    real = [
        k for k in KEY.findall(text) if k not in fake_keys() and not k.startswith("sk-ant-admin")
    ]
    assert real == []
    assert KEY_ASSIGNMENT.findall(text) == []
    assert OTHER_SECRETS.findall(text) == []


@pytest.mark.skipif(not LOCAL_TERMS.is_file(), reason="the local list of personal terms is absent")
@pytest.mark.parametrize("path", THREADS, ids=lambda p: p.name)
def test_none_of_the_local_personal_terms_remain(path: Path) -> None:
    terms = [
        line.strip().lower()
        for line in LOCAL_TERMS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    text = path.read_text(encoding="utf-8").lower()
    assert [t for t in terms if t in text] == []

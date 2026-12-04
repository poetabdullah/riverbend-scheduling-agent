from pathlib import Path

import pytest
from no_binary_files import binary_files, is_binary


@pytest.mark.parametrize(
    ("data", "binary"),
    [(b"plain text\n", False), (b"", False), (b"abc\x00def", True), (b"a" * 9000 + b"\x00", False)],
)
def test_is_binary(data: bytes, binary: bool) -> None:
    assert is_binary(data) is binary


def test_binary_files_reports_only_binary_and_skips_missing(tmp_path: Path) -> None:
    text = tmp_path / "a.txt"
    text.write_text("hello")
    blob = tmp_path / "b.bin"
    blob.write_bytes(b"\x00\x01")
    assert binary_files([str(text), str(blob), str(tmp_path / "gone")]) == [str(blob)]
